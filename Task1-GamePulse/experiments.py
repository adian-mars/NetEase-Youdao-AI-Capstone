"""Offline evaluation with explicit human references. Do not substitute generated labels."""
from collections import defaultdict
from statistics import mean
import argparse,json
from pathlib import Path

def retrieval(cases,k=3):
    if k<1:
        raise ValueError("Invalid cutoff")
    if not cases:
        return {}
    names=set(cases[0]["rankings"])
    out=defaultdict(list)
    seen=set()
    for row in cases:
        if row["id"] in seen or set(row["rankings"])!=names or row.get("reviewed") is not True:
            raise ValueError("Expected unique, reviewed queries and paired methods")
        seen.add(row["id"])
        gold=set(row["relevant"])
        if not gold:
            raise ValueError("Use queries with verified relevant documents")
        for name,items in row["rankings"].items():
            if len(items)!=len(set(items)):
                raise ValueError("Repeated document")
            hits=[i for i,key in enumerate(items[:k],1) if key in gold]
            out[name].append((len(hits)/len(gold),1/hits[0] if hits else 0))
    return {m:dict(n=len(x),recall_at_k=mean(t[0] for t in x),mrr_at_k=mean(t[1] for t in x),k=k) for m,x in out.items()}

def agents(cases):
    if not cases:
        return {}
    names={"single","without_critic","full"}
    out=defaultdict(list)
    seen=set()
    for row in cases:
        if row["id"] in seen or set(row["arms"])!=names or row.get("reviewed") is not True:
            raise ValueError("Incomplete or duplicate evaluation")
        seen.add(row["id"])
        for name,x in row["arms"].items():
            if any(type(x[k])!=bool for k in ("supported","accepted")) or type(x["tokens"])!=int or x["tokens"]<0:
                raise ValueError("Missing judgement or usage")
            out[name].append(x)
    return {m:dict(n=len(xs),**{k:mean(x[k] for x in xs) for k in ("supported","accepted","tokens")}) for m,xs in out.items()}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("file",type=Path)
    data=json.loads(p.parse_args().file.read_text("utf-8-sig"))
    print(json.dumps(dict(retrieval=retrieval(data["retrieval"]),agents=agents(data["agents"])),indent=2))
