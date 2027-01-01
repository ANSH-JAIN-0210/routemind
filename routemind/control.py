"""Operator CLI for evidence-gated releases. Inputs are trusted local JSON/JSONL."""
import argparse
import json
from pathlib import Path
from .release import Contract, Pair, Ledger, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    a=sub.add_parser("audit")
    a.add_argument("--config", required=True); a.add_argument("--pairs", required=True)
    a.add_argument("--output", required=True)
    for command in ("install","decide","observe"):
        p=sub.add_parser(command); p.add_argument("--db",required=True)
        if command=="install": p.add_argument("--report",required=True)
        else:
            p.add_argument("--release",required=True)
            if command=="decide": p.add_argument("--slice",required=True)
            else: p.add_argument("--pairs",required=True)
    args=parser.parse_args()
    def pairs(path):
        with open(path) as f:
            for line in f:
                if line.strip(): yield Pair(**json.loads(line))
    if args.command=="audit":
        cfg=json.loads(Path(args.config).read_text())
        c=cfg["contract"]; c["slices"]=tuple(c["slices"])
        result=audit(Contract(**c),cfg["baseline"],cfg["candidate"],pairs(args.pairs))
        Path(args.output).write_text(json.dumps(result,indent=2)+"\n")
    else:
        ledger=Ledger(args.db)
        if args.command=="install":
            result={"release_id":ledger.install(json.loads(Path(args.report).read_text()))}
        elif args.command=="decide": result=ledger.decide(args.release,args.slice)
        else:
            from collections import Counter
            result=dict(Counter(ledger.observe(args.release,p) for p in pairs(args.pairs)))
    print(json.dumps(result,indent=2))


if __name__=="__main__": main()
