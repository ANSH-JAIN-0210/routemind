import json,statistics
from pathlib import Path
from routemind.replay import MODELS, evaluate, synthetic

def main():
    report={"kind":"synthetic simulation only","seeds":list(range(42,52)),"strategies":{}}
    for strategy in ("cheap","strong","random","static","adaptive","oracle"):
        runs=[evaluate(list(synthetic(seed)),MODELS,strategy,seed)[0] for seed in report["seeds"]]
        report["strategies"][strategy]={metric:{"mean":statistics.mean(vals),"sample_sd":statistics.stdev(vals)} for metric in ("accuracy","mean_cost","cost_per_success","p95_latency_ms") for vals in [[r["overall"][metric] for r in runs]]}
        report["strategies"][strategy]["shift_accuracy_mean"]=statistics.mean(r["phases"]["shift"]["accuracy"] for r in runs)
    Path("results/multi_seed.json").write_text(json.dumps(report,indent=2)+"\n")
if __name__=="__main__":main()
