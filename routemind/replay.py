"""Replay routing over complete per-query outcomes; synthetic generator is a smoke test only."""
import argparse, csv, json, random, math, statistics
from pathlib import Path
from collections import Counter, deque
from .policy import Model, Router, context

MODELS = (Model("small",1,200),Model("medium",3,450),Model("large",8,900))
GROUPS = ("general","math","code","reasoning")

def synthetic(seed=42, n=1800, warmup=300):
    rng=random.Random(seed)
    rates={"general":(.96,.97,.98),"math":(.45,.84,.95),"code":(.59,.87,.95),"reasoning":(.40,.75,.94)}
    for i in range(n):
        group=rng.choice(GROUPS)
        phase="warmup" if i<warmup else ("stable" if i<n*2//3 else "shift")
        probs=list(rates[group])
        if phase=="shift":
            probs[0]-=.18 if group=="general" else .03
            probs[1]-=.27 if group in ("code","math") else .06
        yield {"id":str(i),"group":group,"phase":phase,"outcomes":{m.name:{"success":rng.random()<p,"cost":m.cost,"latency_ms":m.latency_ms} for m,p in zip(MODELS,probs)}}

def load_csv(path):
    """One row per query/model; requires complete binary scored outcomes and common cost units."""
    queries={}
    with open(path,newline="",encoding="utf-8") as f:
        for r in csv.DictReader(f):
            q=queries.setdefault(r["id"],{"id":r["id"],"group":context(r["prompt"]),"phase":r["phase"],"outcomes":{}})
            if r["phase"]!=q["phase"] or context(r["prompt"])!=q["group"] or r["model"] in q["outcomes"]:
                raise ValueError("inconsistent or duplicate query")
            if r["success"] not in ("0","1"): raise ValueError("success must be 0/1")
            cost,lat=float(r["cost"]),float(r["latency_ms"])
            if not all(math.isfinite(x) and x>=0 for x in (cost,lat)): raise ValueError("invalid measurement")
            q["outcomes"][r["model"]]={"success":r["success"]=="1","cost":cost,"latency_ms":lat}
    return list(queries.values())

def evaluate(rows, models, strategy, seed=42, delay=5, feedback_rate=.8, floor=.75, budget=float("inf")):
    rng=random.Random(seed)
    router=Router(models,floor=floor,decay=1 if strategy=="static" else .98)
    eligible=[m for m in models if m.cost<=budget]
    if not eligible: raise ValueError("budget excludes all models")
    pending=deque(); metrics=[]; traces=[]
    for idx,q in enumerate(rows):
        outcomes=q["outcomes"]
        if set(outcomes)!={m.name for m in models}: raise ValueError("incomplete outcome matrix")
        if q["phase"]=="warmup":
            if metrics: raise ValueError("warmup must precede evaluation")
            for m in models: router.update(q["group"],m.name,outcomes[m.name]["success"])
            continue
        while pending and pending[0][0]<=idx:
            _,group,model,success=pending.popleft(); router.update(group,model,success)
        decision="baseline"
        if strategy=="cheap": chosen=min(eligible,key=lambda m:m.cost).name
        elif strategy=="strong": chosen=max(eligible,key=lambda m:m.cost).name
        elif strategy=="random": chosen=rng.choice(eligible).name
        elif strategy=="oracle": chosen=min(eligible,key=lambda m:(not outcomes[m.name]["success"],outcomes[m.name]["cost"])).name
        elif strategy in ("adaptive","static"):
            route=router.select(q["group"],budget=budget); chosen=route["model"]; decision=route["reason"]
        else: raise ValueError("unknown strategy")
        actual=outcomes[chosen]
        metrics.append({**actual,"model":chosen,"phase":q["phase"]})
        traces.append({"id":q["id"],"phase":q["phase"],"group":q["group"],"model":chosen,"reason":decision,**actual})
        # Only observed chosen-model labels are available after warmup; never look ahead.
        if strategy=="adaptive" and rng.random()<feedback_rate:
            pending.append((idx+max(1,delay),q["group"],chosen,actual["success"]))
    def summarize(items):
        costs=[x["cost"] for x in items]; lat=sorted(x["latency_ms"] for x in items); wins=sum(x["success"] for x in items)
        return {"n":len(items),"accuracy":wins/len(items),"total_cost":sum(costs),"mean_cost":statistics.mean(costs),
                "cost_per_success":sum(costs)/wins if wins else None,"p95_latency_ms":lat[math.ceil(.95*len(lat))-1],
                "model_counts":dict(Counter(x["model"] for x in items)),"budget_overruns":sum(x["cost"]>budget for x in items)}
    if not metrics: raise ValueError("no evaluation rows")
    return {"overall":summarize(metrics),"phases":{p:summarize([x for x in metrics if x["phase"]==p]) for p in sorted({x["phase"] for x in metrics})}},traces

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--csv"); ap.add_argument("--models",help="JSON list of name,cost,latency_ms")
    ap.add_argument("--output",default="results/replay.json"); ap.add_argument("--seed",type=int,default=42)
    ap.add_argument("--delay",type=int,default=5); ap.add_argument("--feedback-rate",type=float,default=.8)
    ap.add_argument("--floor",type=float,default=.75)
    args=ap.parse_args()
    if not 0<=args.feedback_rate<=1 or args.delay<1: ap.error("invalid feedback settings")
    if args.csv and not args.models: ap.error("--csv requires --models")
    rows=load_csv(args.csv) if args.csv else list(synthetic(args.seed))
    models=[Model(**m) for m in json.loads(Path(args.models).read_text())] if args.models else MODELS
    result={"kind":"external precomputed replay (not live inference)" if args.csv else "SYNTHETIC smoke test; not real model inference",
            "seed":args.seed,"delay":args.delay,"feedback_rate":args.feedback_rate,"floor":args.floor,"strategies":{}}
    traces=[]
    for s in ("cheap","strong","random","static","adaptive","oracle"):
        result["strategies"][s], detail=evaluate(rows,models,s,args.seed,args.delay,args.feedback_rate,args.floor)
        traces.extend({"strategy":s,**t} for t in detail)
    output=Path(args.output); output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2)+"\n")
    output.with_suffix(".jsonl").write_text("".join(json.dumps(t)+"\n" for t in traces))
    print(json.dumps({s:r["overall"] for s,r in result["strategies"].items()},indent=2))
if __name__=="__main__": main()
