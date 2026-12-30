"""Offline same-game pair and retrieval evaluation against fixed reference labels."""
import json,math
from collections import Counter,defaultdict
from contextlib import closing
from itertools import combinations
from statistics import mean
from desk import PG,local_uri,ROOT,GAMES,identify
from pulse_metrics import terms
from prepare_review import CAMPAIGN
from engine import topic
from discovery import expanded

def metrics(tp,fp,fn):
    return dict(tp=tp,fp=fp,fn=fn,precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,
                f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None)

def ranks(scores):
    return sorted((i for i in scores if scores[i]>0),key=lambda i:(-scores[i],i))

def rrf(*lists):
    scores=Counter()
    for order in lists:
        for rank,i in enumerate(order,1):
            scores[i]+=1/(60+rank)
    return ranks(scores)

def evaluate(rows):
    single=[i for i,r in rows.items() if r['state']=='单一话题']
    groups={}
    for model in ['keyword','refined','bge','desk','expanded']:
        tp=fp=fn=0
        for i,j in combinations(single,2):
            a,b=rows[i],rows[j]
            if a['game']!=b['game']:continue
            same=a['event']==b['event']
            pred=bool(a[model]&b[model])
            tp+=pred and same
            fp+=pred and not same
            fn+=same and not pred
        groups[model]=metrics(tp,fp,fn)
    scores=defaultdict(list)
    skipped=0
    for i in single:
        q=rows[i]
        pool={j:r for j,r in rows.items() if j!=i and q['game']==r['game'] and r['text'].casefold()!=q['text'].casefold()}
        gold={j for j,r in pool.items() if q['event'] in r['topics']}
        if not gold:
            skipped+=1
            continue
        df=Counter(t for r in pool.values() for t in r['tf'])
        avg=mean(r['dl'] for r in pool.values()) or 1
        dense={}
        lex={}
        for j,r in pool.items():
            if q['vec'] and r['vec']:
                dense[j]=sum(x*y for x,y in zip(q['vec'],r['vec']))
            lex[j]=sum(math.log((len(pool)+1)/(df[t]+.5))*r['tf'][t]*2.2/(r['tf'][t]+1.2*(.25+.75*r['dl']/avg)) for t in q['tf'] if t in r['tf'])
        a,b=ranks(lex),ranks(dense)
        for method,order in [('bm25',a),('bge',b),('rrf',rrf(a,b))]:
            hits=[k for k,n in enumerate(order[:3],1) if n in gold]
            scores[method].append((len(hits)/len(gold),1/hits[0] if hits else 0,int(bool(hits))))
    return dict(n=len(rows),single=len(single),missing_vector=sum(not r['vec'] for r in rows.values()),no_positive=skipped,
                pairs=groups,retrieval={k:dict(n=len(v),recall=mean(x[0] for x in v),mrr=mean(x[1] for x in v),hit=mean(x[2] for x in v)) for k,v in scores.items()})

def main():
    raw=json.loads((ROOT/'exports/labels400/GamePulse_400.json').read_text('utf8'))['records']
    rows={r['n']:r for r in raw}
    assert len(rows)==len(raw)==400
    with closing(PG(local_uri())) as db:
        refs=db.execute("""select r.rank_no,p.game,p.rev,r.split,p.id from review_set r join posts p on r.pid=p.id and r.rev=p.rev where campaign=?""",(CAMPAIGN,)).fetchall()
        assert len(refs)==len(rows)
        vecs=defaultdict(list)
        for n,game,rev,split,pid in refs:
            r=rows[n]
            assert (GAMES[game],rev,split)==(r["game"],r['rev'],r['split'])
            tf=Counter(terms(r['text']))
            r.update(expanded={expanded(r['text'],identify)}-{None},keyword={topic(r['text'])}-{''},refined={topic(r['text'],'refined')}-{''},desk={identify(r['text'])}-{None},bge=set(),tf=tf,dl=sum(tf.values()))
        for n,eid,v in db.execute("""select r.rank_no,b.eid,b.vec::text from review_set r join bge_parts b on r.pid=b.pid where r.campaign=? and b.model='bge' order by r.rank_no,b.seq""",(CAMPAIGN,)):
            if eid:rows[n]['bge'].add(eid)
            vecs[n].append(json.loads(v))
    for n,r in rows.items():
        vec=[sum(v) for v in zip(*vecs[n])]
        norm=math.sqrt(sum(x*x for x in vec)) or 1
        r['vec']=[x/norm for x in vec]
    result={split:evaluate({n:r for n,r in rows.items() if r['split']==split}) for split in ('dev','holdout')}
    print(result)
    (ROOT/'exports/labels400/metrics.json').write_text(json.dumps(result,indent=2),'utf8')
if __name__=='__main__':main()
