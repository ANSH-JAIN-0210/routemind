"""Opt-in real inference collector for exact-answer benchmark prompts.
Input JSONL: id,prompt,answer,phase. Models JSON: name,cost,latency_ms,
where cost is an estimated upper bound, plus input_price_per_million and output_price_per_million.
"""
import argparse,csv,json,os,time
from pathlib import Path

def normalize(text): return " ".join(text.strip().casefold().split())

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--dataset",required=True);p.add_argument("--models",required=True)
    p.add_argument("--output",required=True);p.add_argument("--max-calls",type=int,required=True)
    p.add_argument("--max-tokens",type=int,default=64);p.add_argument("--max-estimated-total",type=float,required=True)
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    queries=[json.loads(x) for x in Path(a.dataset).read_text().splitlines() if x.strip()]
    models=json.loads(Path(a.models).read_text())
    count=len(queries)*len(models)
    estimate=len(queries)*sum(m["cost"] for m in models)
    if not queries or not models or a.max_tokens<=0 or count>a.max_calls or estimate>a.max_estimated_total:
        p.error("empty input or estimated budget/call limit exceeded")
    if len({q["id"] for q in queries})!=len(queries): p.error("duplicate ids")
    if Path(a.output).exists(): p.error("output exists; choose a fresh path")
    print(json.dumps({"calls":count,"estimated_cost":estimate,"execute":a.execute}))
    if not a.execute: return
    from litellm import completion
    # Estimates are not provider-enforced spend caps; provider prices and tokenization can vary.
    total=0
    with open(a.output,"x",newline="",encoding="utf-8") as f:
        fields=["id","prompt","phase","model","success","cost","latency_ms","answer","prediction","prompt_tokens","completion_tokens"]
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for q in queries:
            for m in models:
                if total+m["cost"]>a.max_estimated_total: raise RuntimeError("estimated remaining budget exhausted; partial matrix")
                start=time.monotonic()
                res=completion(model=m["name"],messages=[{"role":"user","content":q["prompt"]}],max_tokens=a.max_tokens,temperature=0,timeout=30,num_retries=0)
                elapsed=(time.monotonic()-start)*1000
                pred=res.choices[0].message.content or ""
                usage=res.usage
                if not usage: raise RuntimeError("provider did not report usage; partial matrix")
                cost=(usage.prompt_tokens*m["input_price_per_million"]+usage.completion_tokens*m["output_price_per_million"])/1e6
                total+=cost
                writer.writerow({"id":q["id"],"prompt":q["prompt"],"phase":q["phase"],"model":m["name"],"success":int(normalize(pred)==normalize(q["answer"])),"cost":cost,"latency_ms":elapsed,"answer":q["answer"],"prediction":pred,"prompt_tokens":usage.prompt_tokens,"completion_tokens":usage.completion_tokens})
                f.flush()
                if total>a.max_estimated_total: raise RuntimeError("measured cost exceeded chosen threshold; partial matrix")
if __name__=="__main__":main()
