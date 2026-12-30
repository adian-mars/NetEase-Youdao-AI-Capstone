"""Small fixed regression fixtures, not an independent retrieval benchmark."""
from contextlib import closing
from engine import PG
from start_db import local_uri
from pulse_metrics import bm25
from desk import RULES
import re
CUT=1797494400
CASES=[("2767030","性能优化","插帧优化"),("1203220","性能优化",None),
       ("2767030","社区氛围",None),("2767030","平衡性",None),("1203220","作弊",None)]

def check(docs):
    results=[]
    for game,q,expected in CASES:
        pool=[body for g,t,body in docs if game==g and CUT-37*86400<=t<CUT]
        if not pool or (expected and not any(expected in s for s in pool)):
            raise ValueError("Missing fixture")
        scores=bm25(q,pool)
        best=pool[scores.index(max(scores))] if max(scores)>0 else None
        picks=[pool[0],best,next((s for s in pool if re.search(RULES[q],s,re.I)),None)]
        results.append([bool(s and expected in s) if expected else s is None for s in picks])
    return [sum(column) for column in zip(*results)]

if __name__=='__main__':
    with closing(PG(local_uri())) as db:
        print("latest / BM25>0 / topic gate",check(db.execute("select game,t,body from docs order by t desc,id").fetchall()),"of",len(CASES))
