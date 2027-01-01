"""Offline policy construction, time-machine comparisons, and budgeted shadow plans.

No model calls. Train/construct on one cohort, audit a disjoint cohort, evaluate
on a third. Cost and latency evidence must be provided by the caller.
"""
from collections import defaultdict
from math import isfinite
from .release import Pair, Contract, audit


def validate(rows):
    rows=list(rows)
    if not rows: raise ValueError("empty cohort")
    ids=set(); models=set(rows[0]["outcomes"])
    if not models: raise ValueError("no models")
    for r in rows:
        if not isinstance(r["id"],str) or not r["id"] or r["id"] in ids:
            raise ValueError("nonunique event id")
        ids.add(r["id"])
        if not isinstance(r["group"],str) or not r["group"] or set(r["outcomes"])!=models:
            raise ValueError("incomplete matrix or group")
        for o in r["outcomes"].values():
            if type(o["success"]) is not bool or not isfinite(o["cost"]) or o["cost"]<0:
                raise ValueError("invalid outcome")
    return rows,ids,models


def compare(rows,baseline,candidate):
    """Paired policy comparison, including minority-slice quality debt."""
    rows,_,models=validate(rows)
    groups=set(r["group"] for r in rows)
    if "__overall__" in groups: raise ValueError("reserved slice")
    if groups-set(baseline) or groups-set(candidate):
        raise ValueError("missing policy group")
    stats=defaultdict(lambda:dict(n=0,baseline_wins=0,candidate_wins=0,
                                  regressions=0,improvements=0,baseline_cost=0.,candidate_cost=0.))
    for r in rows:
        g=r["group"]; b,c=baseline[g],candidate[g]
        if b not in models or c not in models: raise ValueError("unknown model")
        x,y=r["outcomes"][b],r["outcomes"][c]
        for k in (g,"__overall__"):
            s=stats[k]; s["n"]+=1; s["baseline_wins"]+=x["success"];s["candidate_wins"]+=y["success"]
            s["regressions"]+=int(x["success"] and not y["success"])
            s["improvements"]+=int(y["success"] and not x["success"])
            s["baseline_cost"]+=x["cost"];s["candidate_cost"]+=y["cost"]
    for s in stats.values():
        n=s["n"]; s["baseline_success"]=s["baseline_wins"]/n;s["candidate_success"]=s["candidate_wins"]/n
        s["delta"]=s["candidate_success"]-s["baseline_success"]
        s["quality_debt"]=s["regressions"]/n
        s["cost_saving"]=1-s["candidate_cost"]/s["baseline_cost"] if s["baseline_cost"] else None
    return dict(stats)


def optimize(construction, audit_rows, test, contract:Contract, baseline):
    """Construct cheapest empirical noninferior candidate, certify, then test."""
    train,ti,models=validate(construction); au,ai,am=validate(audit_rows); te,ei,em=validate(test)
    if ti&ai or ti&ei or ai&ei: raise ValueError("cohort overlap")
    if models!=am or models!=em or set(baseline)!=set(contract.slices):
        raise ValueError("inconsistent models or slices")
    if any(m not in models for m in baseline.values()): raise ValueError("unknown baseline")
    if any(r["group"] not in baseline or r["group"]=="__overall__" for r in train+au+te):
        raise ValueError("undeclared or reserved slice")
    candidate=dict(baseline); by=defaultdict(list)
    for r in train: by[r["group"]].append(r)
    for g,rs in by.items():
        old=sum(r["outcomes"][baseline[g]]["success"] for r in rs)/len(rs)
        eligible=[m for m in models if sum(r["outcomes"][m]["success"] for r in rs)/len(rs)>=old-contract.max_quality_loss]
        candidate[g]=min(eligible,key=lambda m:(sum(r["outcomes"][m]["cost"] for r in rs),m))
    def pair(r):
        g=r["group"]; b,c=baseline[g],candidate[g]; x,y=r["outcomes"][b],r["outcomes"][c]
        return Pair(r["id"],g,b,c,x["success"],y["success"],x["cost"],y["cost"])
    report=audit(contract,baseline,candidate,map(pair,au))
    return {"release":report,"construction_n":len(train),"audit_n":len(au),"test_n":len(te),
            "ungated":compare(te,baseline,candidate),"gated":compare(te,baseline,report["approved"])}


def shadow_plan(candidates,budget,max_calls):
    """Plan paired shadow calls under a cost cap and call count, no execution.

    Each candidate is (slice, model, estimated_pair_cost, priority). Greedy
    priority/cost is a heuristic; purposive selection is not audit evidence.
    """
    if not isfinite(budget) or budget<0 or type(max_calls) is not int or max_calls<0:
        raise ValueError("invalid budget")
    items=list(candidates); seen=set()
    for s,m,c,p in items:
        if (not s or not m or (s,m) in seen or not isfinite(c) or c<0
                or not isfinite(p) or p<0): raise ValueError("invalid candidate")
        seen.add((s,m))
    chosen=[]; cost=0.;calls=0
    for s,m,c,p in sorted(items,key=lambda x:(-x[3]/max(x[2],1e-12),x[0],x[1])):
        if calls+2<=max_calls and cost+c<=budget:
            chosen.append({"slice":s,"model":m,"estimated_pair_cost":c,"priority":p})
            cost+=c;calls+=2
    return {"selected":chosen,"estimated_cost":cost,"calls":calls,"unallocated_budget":budget-cost,
            "sampling":"purposeful; not representative certification evidence"}
