"""SPROUT release audit: separate proposal, audit and held-out test partitions."""
import argparse
import json
import random
from pathlib import Path
from collections import defaultdict
from .sprout_replay import load, digest, MODELS
from routemind.release import Contract, Pair, audit


def run(validation,test):
    if not validation or not test or len({r[0] for r in validation+test}) != len(validation)+len(test):
        raise ValueError("nonempty disjoint unique keys required")
    rows=list(validation)
    random.Random(42).shuffle(rows)
    construction, audit_rows=rows[:len(rows)//2],rows[len(rows)//2:]
    by=defaultdict(list)
    for row in construction: by[row[1]].append(row)
    # All domains declared before audit; unknown test domains excluded and counted.
    slices=tuple(sorted(by))
    strongest=max(MODELS,key=lambda m:sum(r[2][m]["success"] for r in construction))
    baseline={s:strongest for s in slices}
    candidate={}
    for s,subset in by.items():
        p=sum(r[2][strongest]["success"] for r in subset)/len(subset)
        eligible=[m for m in MODELS if sum(r[2][m]["success"] for r in subset)/len(subset)>=p-.025]
        candidate[s]=min(eligible,key=lambda m:sum(r[2][m]["cost"] for r in subset))
    c=Contract(slices,min_pairs=100,max_quality_loss=.05)
    def pair(row):
        key,s,o=row
        b,a=baseline[s],candidate[s]
        return Pair(str(key),s,b,a,o[b]["success"],o[a]["success"],o[b]["cost"],o[a]["cost"])
    report=audit(c,baseline,candidate,(pair(r) for r in audit_rows if r[1] in by))
    known=[r for r in test if r[1] in by]
    def score(mapping):
        vals=[o[mapping[s]] for _,s,o in known]
        return {"n":len(vals),"success_rate":sum(v["success"] for v in vals)/len(vals) if vals else None,
                "estimated_cost_usd":sum(v["cost"] for v in vals)}
    return {"kind":"published inference outcome replay, not live inference",
            "construction_n":len(construction),"audit_n":report["audit_n"],
            "unknown_audit_domains":sum(r[1] not in by for r in audit_rows),
            "unknown_test_domains":len(test)-len(known),
            "baseline":score(baseline),"ungated":score(candidate),"gated":score(report["approved"]),
            "report":report}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--validation",required=True); p.add_argument("--test",required=True)
    p.add_argument("--output",default="results/release_sprout.json")
    a=p.parse_args()
    v,vr=load(a.validation);t,tr=load(a.test)
    result=run(v,t)
    result.update(source="https://huggingface.co/datasets/CARROT-LLM-Routing/SPROUT",
                  excluded={"validation":vr,"test":tr},sha256={"validation":digest(a.validation),"test":digest(a.test)},
                  illustrative_prices=MODELS)
    Path(a.output).write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:result[k] for k in ("baseline","ungated","gated")},indent=2))

if __name__=="__main__": main()
