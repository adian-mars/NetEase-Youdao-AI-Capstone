"""Independent sparse-vector baseline using local archives only. Never calls a provider."""
from collections import Counter
from math import log,sqrt
import re,unicodedata
from evidence_audit import archives,ROOT,read,dump,long_key,samples
from expanded_batch import NEW
from offline_replay import redact

def features(text):
    words=re.findall(r"[^\W\d_]+",unicodedata.normalize('NFKC',text).casefold())
    # Character trigrams preserve partial overlap among inflections.
    return Counter(w[i:i+3] for w in words if len(w)>=3 for i in range(len(w)-2))

def unit(text,weight):
    vector={k:(1+log(n))*weight[k] for k,n in features(text).items() if k in weight}
    norm=sqrt(sum(x*x for x in vector.values())) or 1
    return {k:v/norm for k,v in vector.items()}

def run():
    reviews=samples([ROOT/'Backloggd_samples.json'])
    posts=archives()
    queries=read(ROOT/'Expanded_eval.json')
    results=[]
    for game in sorted({q['game'] for q in queries}):
        docs=[(redact(body),url) for _,g,_,_,body,url in posts if g==game]
        df=Counter(k for body,_ in docs for k in features(body))
        weight={k:log((len(docs)+1)/(n+1))+1 for k,n in df.items()}
        vectors=[(body,url,unit(body,weight)) for body,url in docs]
        for q in queries:
            if q['game']!=game:continue
            source=reviews[q['index']-1]
            if source['url']!=q['url']:raise ValueError('Edited source')
            original=long_key(game,source['text'])
            a=unit(q['text'],weight)
            pattern=NEW[q['topic']][0]
            ranking=[]
            for body,url,b in vectors:
                if not re.search(pattern,body,re.I):continue
                if original and long_key(game,body)==original:continue
                score=sum(v*b.get(k,0) for k,v in a.items())
                if score>0:ranking.append((score,url))
            best,url=max(ranking,default=(0,None))
            same=bool(url and q['lexical'] and url==q['lexical']['url'])
            results.append(dict(index=q['index'],topic=q['topic'],bge_available=q['encoded'],
                positive_score=bool(url),score=round(best,5),url=url,same_as_bm25=same))
    dump(ROOT/'Sparse_control.json',results)
    for group in (results,[r for r in results if not r['bge_available']]):
        print(len(group),sum(x['positive_score'] for x in group),sum(x['same_as_bm25'] for x in group))
    return results
if __name__=='__main__':run()

