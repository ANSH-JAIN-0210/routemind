"""Multi-seed controlled migration benchmark with disjoint cohorts."""
import json
import random
import statistics
import time
from pathlib import Path
from routemind.optimizer import optimize
from routemind.release import Contract

SLICES=("general","code","math","reasoning")
BASE={s:"strong" for s in SLICES}
def sample(seed,split,n):
    r=random.Random(seed);out=[]
    for group in SLICES:
        for i in range(n):
            x=r.random()
            rates={"strong":.92,"medium":.91 if group!="reasoning" else .90,
                   "cheap":.925 if group in ("general","code") else .72}
            costs={"strong":.01,"medium":.005,"cheap":.002}
            out.append({"id":f"{split}-{group}-{i}","group":group,"outcomes":{
                m:{"success":x<p,"cost":costs[m]} for m,p in rates.items()}})
    return out

def run():
    seeds=[11,22,33,44,55];runs=[];started=time.perf_counter()
    for seed in seeds:
        r=optimize(sample(seed,"construction",2500),sample(seed+100,"audit",2500),
                   sample(seed+200,"test",2500),
                   Contract(SLICES,max_quality_loss=.075,min_pairs=500),BASE)
        runs.append({"seed":seed,"construction_n":r["construction_n"],"audit_n":r["audit_n"],
                     "test_n":r["test_n"],"candidate":r["release"]["candidate"],
                     "approved":r["release"]["approved"],"gated":r["gated"],"ungated":r["ungated"]})
    def mean(metric):return statistics.mean(x["gated"]["__overall__"][metric] for x in runs)
    return {"kind":"synthetic paired outcomes; no LLM calls, costs are scenario units",
            "seeds":seeds,"total_paired_rows":sum(r["construction_n"]+r["audit_n"]+r["test_n"] for r in runs),
            "held_out_rows":sum(r["test_n"] for r in runs),"wall_seconds_local":round(time.perf_counter()-started,3),
            "mean_baseline_success":mean("baseline_success"),"mean_gated_success":mean("candidate_success"),
            "mean_saving":mean("cost_saving"),"runs":runs}

if __name__=="__main__":
    result=run()
    Path("results/v1_benchmark.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="runs"},indent=2))
