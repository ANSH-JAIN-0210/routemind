"""Replay on SPROUT published outcomes, without generating new LLM responses.
Prices are explicitly illustrative historical-style scenario rates, not current billed prices.
No latency field available; never fabricate one.
"""
import argparse, hashlib, json, math, random, statistics
from collections import Counter, deque
from pathlib import Path
from routemind.policy import Model, Router
MODELS={
 "openai-gpt-4o-mini":(.15,.60),
 "openai-gpt-4o":(2.50,10.00),
 "aws-claude-3-5-sonnet-v1":(3.00,15.00),
}
def digest(path):
    h=hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def load(path):
    import pyarrow.parquet as pq
    columns=["key","dataset",*MODELS]
    rows=[]; rejected=0
    for batch in pq.ParquetFile(path).iter_batches(columns=columns,batch_size=512):
        for row in batch.to_pylist():
            outcomes={}
            for model,(ip,op) in MODELS.items():
                r=row[model]
                if not r or any(r.get(k) is None for k in ("score","num_input_tokens","num_output_tokens")):break
                score=r["score"]; a=r["num_input_tokens"]; b=r["num_output_tokens"]
                if not (math.isfinite(score) and 0<=score<=1 and a>=0 and b>=0):break
                outcomes[model]={"score":score,"success":score>=.8,"cost":(a*ip+b*op)/1e6}
            if len(outcomes)==len(MODELS):rows.append((row["key"],row["dataset"],outcomes))
            else:rejected+=1
    return rows,rejected
def run(validation,test,seed=42):
    rng=random.Random(seed)
    # Ordered by domain: controlled artificial workload mix, not a natural temporal drift.
    warm=list(validation);rng.shuffle(warm)
    pool=[Model(m,statistics.mean(r[2][m]["cost"] for r in warm),0) for m in MODELS]
    cheapest=min(pool,key=lambda m:m.cost).name
    best=max(MODELS,key=lambda m:statistics.mean(r[2][m]["success"] for r in warm))
    ordered=list(test);rng.shuffle(ordered);ordered.sort(key=lambda r:r[1])
    results={}
    for strategy in ("cheap","best_validation","random","static","adaptive","adaptive_explore","oracle"):
        rs=Router(pool,floor=.75,decay=1 if strategy=="static" else .98)
        for _,group,outcomes in warm:
            for m in MODELS:rs.update(group,m,outcomes[m]["success"])
        queue=deque(); chosen=[]; randomizer=random.Random(seed)
        for i,(key,group,outcomes) in enumerate(ordered):
            while queue and queue[0][0]<=i:
                _,g,m,s=queue.popleft();rs.update(g,m,s)
            if strategy=="cheap":model=cheapest
            elif strategy=="best_validation":model=best
            elif strategy=="random":model=randomizer.choice(list(MODELS))
            elif strategy=="oracle":model=min(MODELS,key=lambda m:(not outcomes[m]["success"],outcomes[m]["cost"]))
            elif strategy=="adaptive_explore" and randomizer.random()<.05:model=randomizer.choice(list(MODELS))
            else:model=rs.select(group)["model"]
            o=outcomes[model]
            chosen.append((key,group,model,o))
            if strategy.startswith("adaptive") and randomizer.random()<.8:queue.append((i+5,group,model,o["success"]))
        def summarize(vec):
            n=len(vec);wins=sum(v[3]["success"] for v in vec);cost=sum(v[3]["cost"] for v in vec)
            return {"n":n,"success_rate":wins/n,"mean_judge_score":statistics.mean(v[3]["score"] for v in vec),"estimated_cost_usd":cost,"cost_per_success_usd":cost/wins if wins else None,"model_counts":dict(Counter(v[2] for v in vec))}
        results[strategy]={"overall":summarize(chosen),"domains":{g:summarize([v for v in chosen if v[1]==g]) for g in sorted({v[1] for v in chosen})}}
    return results,best,cheapest
def main():
    p=argparse.ArgumentParser();p.add_argument("--validation",required=True);p.add_argument("--test",required=True);p.add_argument("--output",default="results/sprout_replay.json");a=p.parse_args()
    val,vr=load(a.validation);test,tr=load(a.test)
    if not val or not test:raise ValueError("empty split")
    if len({r[0] for r in val+test})!=len(val)+len(test):raise ValueError("duplicate or overlapping keys")
    results,best,cheap=run(val,test)
    report={"source":"https://huggingface.co/datasets/CARROT-LLM-Routing/SPROUT","kind":"published inference outcome replay; no live inference","sha256":{"validation":digest(a.validation),"test":digest(a.test)},"n_validation":len(val),"n_test":len(test),"excluded":{"validation":vr,"test":tr},"success_rule":"published judge score >= 0.8","pricing":"illustrative USD per million input/output tokens, not billed charges","prices":MODELS,"latency":None,"ordering":"test domain blocks, random permutation within domains, seed 42","feedback":"5-request delay, 80% independently observed chosen model labels","calibration_cost_not_charged":True,"best_validation":best,"cheapest_validation":cheap,"strategies":results}
    Path(a.output).write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({s:v["overall"] for s,v in results.items()},indent=2))
if __name__=="__main__":main()
