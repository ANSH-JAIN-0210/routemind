"""Deterministic synthetic scale and slice-regression demo; not live inference."""
import json
import random
import tempfile
from pathlib import Path
from dataclasses import asdict
from routemind.release import Contract, Pair, audit, Ledger


def run():
    rng=random.Random(42)
    contract=Contract(("general","code","math","reasoning"),max_quality_loss=.05,
                      min_pairs=2000,monitor_window=400)
    baseline={s:"strong" for s in contract.slices}
    candidate={s:"cheap" for s in contract.slices}
    sizes={"general":50000,"code":30000,"math":15000,"reasoning":5000}
    def sample(split):
        rows=[]
        for s,n in sizes.items():
            for i in range(n):
                x=rng.random()
                old=x<.92
                new=x<(.72 if s=="reasoning" else .925)
                rows.append(Pair(f"{split}-{s}-{i}",s,"strong","cheap",old,new,.01,.002))
        return rows
    report=audit(contract,baseline,candidate,sample("audit"))
    rows=sample("test")  # fresh IDs and independent random draws, no re-tuning
    def metrics(mapping):
        n=len(rows)
        return {"pairs":n,"success_rate":sum(p.candidate_ok if mapping[p.slice]=="cheap" else p.baseline_ok for p in rows)/n,
                "scenario_cost_units":sum(p.candidate_cost if mapping[p.slice]=="cheap" else p.baseline_cost for p in rows),
                "success_by_slice":{s:sum(p.candidate_ok if mapping[s]=="cheap" else p.baseline_ok for p in rows if p.slice==s)/n for s,n in sizes.items()}}
    with tempfile.TemporaryDirectory() as d:
        ledger=Ledger(Path(d)/"release.sqlite")
        rid=ledger.install(report)
        healthy=ledger.decide(rid,"general")
        for i in range(contract.monitor_window):
            ledger.observe(rid,Pair(f"shadow-{i}","general","strong","cheap",True,False,.01,.002))
        after=Ledger(Path(d)/"release.sqlite").decide(rid,"general")
        other=ledger.decide(rid,"code")
    return {"kind":"synthetic paired outcomes; no provider calls, no measured latency or billing",
            "seed":42,"audit_pairs":sum(sizes.values()),"independent_test_pairs":len(rows),"contract":asdict(contract),"baseline":metrics(baseline),
            "unrestricted_candidate":metrics(candidate),"gated_candidate":metrics(report["approved"]),
            "audit":report,"drift_injection":{"before":healthy,"after_restart":after,
                                             "unaffected_slice":other,"paired_events":contract.monitor_window}}

if __name__=="__main__":
    result=run()
    Path("results/release_stress.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:result[k] for k in ("baseline","unrestricted_candidate","gated_candidate","drift_injection")},indent=2))
