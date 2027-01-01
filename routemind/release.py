"""Evidence-gated routing release controller. No provider calls or prompt storage.

Audit inputs are paired, externally scored outcomes on a held-out sample.
Bounds assume independent paired samples from each declared slice.
"""
from dataclasses import dataclass, asdict
from collections import defaultdict
from math import isfinite, log, sqrt
import hashlib
import json
import sqlite3
from contextlib import closing


@dataclass(frozen=True)
class Contract:
    slices: tuple[str, ...]
    max_quality_loss: float = .025
    min_cost_saving: float = .10
    alpha: float = .05
    min_pairs: int = 500
    monitor_window: int = 200
    monitor_loss: float = .05
    max_monitor_windows: int = 100

    def __post_init__(self):
        if (not self.slices or len(set(self.slices)) != len(self.slices)
                or any(not isinstance(s, str) or not s for s in self.slices)):
            raise ValueError("declare unique slices")
        if not (0 <= self.max_quality_loss <= 1 and 0 <= self.min_cost_saving <= 1
                and 0 < self.alpha < 1 and 0 <= self.monitor_loss <= 1
                and self.min_pairs >= 2 and self.monitor_window >= 2
                and self.max_monitor_windows >= 1):
            raise ValueError("invalid contract")


@dataclass(frozen=True)
class Pair:
    event_id: str
    slice: str
    baseline_model: str
    candidate_model: str
    baseline_ok: bool
    candidate_ok: bool
    baseline_cost: float
    candidate_cost: float

    def __post_init__(self):
        if not all(isinstance(x, str) and x for x in
                   (self.event_id, self.slice, self.baseline_model, self.candidate_model)):
            raise ValueError("invalid identity")
        if type(self.baseline_ok) is not bool or type(self.candidate_ok) is not bool:
            raise ValueError("paired binary labels required")
        if not all(isfinite(x) and x >= 0 for x in (self.baseline_cost, self.candidate_cost)):
            raise ValueError("invalid costs")


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def audit(contract, baseline, candidate, pairs):
    """Audit predeclared fixed maps. Simultaneous one-sided Hoeffding bounds.

    Cost savings are empirical, not a confidence guarantee. A candidate can only
    be enabled on slices whose audit passes, and only with an aggregate cost win.
    """
    groups = set(contract.slices)
    if set(baseline) != groups or set(candidate) != groups:
        raise ValueError("both maps must cover exactly the declared slices")
    if any(not isinstance(m, str) or not m for m in (*baseline.values(), *candidate.values())):
        raise ValueError("invalid model name")
    by = defaultdict(list)
    ids = set()
    for p in pairs:
        if p.event_id in ids:
            raise ValueError("duplicate audit event")
        ids.add(p.event_id)
        if (p.slice not in groups or p.baseline_model != baseline[p.slice]
                or p.candidate_model != candidate[p.slice]):
            raise ValueError("pair does not match frozen maps")
        if p.baseline_model == p.candidate_model and (p.baseline_ok != p.candidate_ok
                or p.baseline_cost != p.candidate_cost):
            raise ValueError("unchanged route must reuse identical outcome")
        by[p.slice].append(p)
    stats = {}
    approved = dict(baseline)
    for s in contract.slices:
        rows = by[s]
        n = len(rows)
        delta = sum(int(p.candidate_ok)-int(p.baseline_ok) for p in rows)/n if n else None
        # Differences lie in [-1,1]; apply Bonferroni across declared slices.
        lower = max(-1., delta-sqrt(2*log(len(groups)/contract.alpha)/n)) if n else None
        old = sum(p.baseline_cost for p in rows)
        new = sum(p.candidate_cost for p in rows)
        saving = (old-new)/old if old else None
        passed = (candidate[s] != baseline[s] and n >= contract.min_pairs
                  and lower >= -contract.max_quality_loss and saving is not None
                  and saving >= contract.min_cost_saving)
        if passed:
            approved[s] = candidate[s]
        stats[s] = dict(n=n, quality_delta=delta, lower_bound=lower,
                        baseline_cost=old, candidate_cost=new,
                        empirical_saving=saving, approved=passed,
                        reason=("unchanged" if candidate[s] == baseline[s] else
                                "insufficient_pairs" if n < contract.min_pairs else
                                "quality_bound_failed" if lower < -contract.max_quality_loss else
                                "cost_gate_failed" if not passed else "passed"))
    old = sum(v["baseline_cost"] for v in stats.values())
    new = sum(v["candidate_cost"] if v["approved"] else v["baseline_cost"] for v in stats.values())
    # A partial rollout is useful only when it saves cost on observed mix.
    saving = (old-new)/old if old else None
    if saving is None or saving < contract.min_cost_saving:
        approved = dict(baseline)
    result = dict(contract=asdict(contract), baseline=dict(baseline), candidate=dict(candidate),
                  approved=approved, slices=stats, proposed_mix_saving=saving,
                  audit_n=len(ids), audit_digest=fingerprint(sorted(
                      fingerprint(asdict(p)) for rows in by.values() for p in rows)),
                  enabled=approved != baseline)
    result["release_id"] = fingerprint(result)
    return result


class Ledger:
    """SQLite single-node controller; transactional, durable shadow monitoring.

    A trusted operator installs a locally generated report. Hash is integrity,
    not authentication. Never pass an untrusted release report to install().
    """
    def __init__(self, path):
        self.path = str(path)
        with closing(self._connect()) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS releases(id TEXT PRIMARY KEY, report TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS routes(
                release_id TEXT, slice TEXT, model TEXT NOT NULL,
                position INTEGER NOT NULL DEFAULT 0, delta INTEGER NOT NULL DEFAULT 0,
                windows INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL DEFAULT 'approved',
                PRIMARY KEY(release_id,slice));
            CREATE TABLE IF NOT EXISTS events(
                release_id TEXT, event_id TEXT, digest TEXT NOT NULL,
                PRIMARY KEY(release_id,event_id));
            """)

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def install(self, report):
        rid = report["release_id"]
        if fingerprint({k:v for k,v in report.items() if k != "release_id"}) != rid:
            raise ValueError("release digest mismatch")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM releases WHERE id=?", (rid,)).fetchone():
                return rid  # never reset a revoked release
            db.execute("INSERT INTO releases VALUES (?,?)", (rid, json.dumps(report)))
            for s, m in report["approved"].items():
                db.execute("INSERT INTO routes(release_id,slice,model,reason) VALUES (?,?,?,?)",
                           (rid,s,m,"approved" if m != report["baseline"][s] else "baseline"))
        return rid

    def decide(self, release_id, slice):
        with closing(self._connect()) as db:
            row = db.execute("SELECT model,reason,windows FROM routes WHERE release_id=? AND slice=?",
                             (release_id,slice)).fetchone()
        if row is None:
            raise ValueError("unknown release or slice")
        return dict(release_id=release_id, slice=slice, model=row[0], reason=row[1],
                    completed_windows=row[2])

    def observe(self, release_id, pair):
        """Record one paired independently scored shadow event, exactly once.
        Stop on statistically supported degradation, or expire evidence horizon.
        A stopped slice cannot be reactivated by replaying install().
        """
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            record = db.execute("SELECT report FROM releases WHERE id=?", (release_id,)).fetchone()
            if record is None:
                raise ValueError("unknown release")
            report = json.loads(record[0])
            s = pair.slice
            if (s not in report["baseline"] or pair.baseline_model != report["baseline"][s]
                    or pair.candidate_model != report["approved"][s]
                    or pair.baseline_model == pair.candidate_model):
                raise ValueError("pair does not match approved shadow route")
            digest = fingerprint(asdict(pair))
            prior = db.execute("SELECT digest FROM events WHERE release_id=? AND event_id=?",
                               (release_id,pair.event_id)).fetchone()
            if prior:
                if prior[0] != digest:
                    raise ValueError("conflicting duplicate event")
                return "duplicate"
            model,pos,delta,windows,reason = db.execute(
                "SELECT model,position,delta,windows,reason FROM routes WHERE release_id=? AND slice=?",
                (release_id,s)).fetchone()
            if reason != "approved":
                return reason
            db.execute("INSERT INTO events VALUES (?,?,?)", (release_id,pair.event_id,digest))
            pos += 1
            delta += int(pair.candidate_ok)-int(pair.baseline_ok)
            c = report["contract"]
            if pos == c["monitor_window"]:
                windows += 1
                # Union bound over all predeclared windows and slices.
                upper = delta/pos + sqrt(2*log(len(c["slices"])*c["max_monitor_windows"]/c["alpha"])/pos)
                if upper < -c["monitor_loss"]:
                    model,reason = report["baseline"][s],"drift_rollback"
                elif windows >= c["max_monitor_windows"]:
                    model,reason = report["baseline"][s],"audit_expired"
                pos,delta = 0,0
            db.execute("UPDATE routes SET model=?,position=?,delta=?,windows=?,reason=? WHERE release_id=? AND slice=?",
                       (model,pos,delta,windows,reason,release_id,s))
            return reason
