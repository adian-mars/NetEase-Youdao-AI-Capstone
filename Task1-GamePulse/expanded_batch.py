from cross_platform import GAMES,OUT,RULES,read,dump,encode,samples,period,draft,local_uri
from backloggd_batch import passage
from collections import Counter
from datetime import datetime,timezone
from offline_replay import redact
from cross_platform import START,END
import re,os,json,psycopg
ROOT=OUT/"dec27"
NEW={
 "平衡性":(r"\b(?:imbalanc\w*|unbalanced|balance[ds]?|balancing|nerf\w*|buffs?|overpowered|desbalance\w*|equilibrio|equilíbrio)\b|平衡|削弱|加强","哪些角色、技能或阵容让你感到强弱差距明显？"),
 "匹配机制":(r"\b(?:match[\s-]?making|smurfs?|smurfing|sbmm|emparejamiento|pareamento)\b|匹配机制|匹配系统|匹配到|炸鱼","哪种模式下的双方实力差距最影响体验？"),
 "性能优化":(r"\b(?:optimi[sz]\w*|otimiza\w*|frame ?drops?|stuttering|crash(?:es|ed|ing)?|low fps|fps drops?|laggy)\b|优化|掉帧|卡顿|闪退","在哪种配置和场景下遇到卡顿或闪退？"),
 "社区氛围":(r"\b(?:toxic\w*|toxicit\w*|tóxic\w*|racis[mt]\w*|harassment|slurs?)\b|嘴臭|辱骂|人身攻击","哪类游戏互动让你想要屏蔽消息或举报？"),
 "付费定价":(r"\b(?:moneti[sz]\w*|microtransactions?|overpriced|pay.to.win|p2w|battle ?pass|loot ?boxes|gacha|monetiza\w*)\b|氪金|抽卡|通行证|定价","购买或放弃购买时，你最在意价格、奖励还是获取方式？")
}
def prepare(complete=False):
    rows=samples([ROOT/'Backloggd_samples.json'])
    queries=[]
    for i,r in enumerate(rows,1):
        if r['text'].casefold()=='this review contains spoilers':continue
        for k,(pat,_) in NEW.items():
            m=re.search(pat,r['text'],re.I)
            if not m:continue
            pos=m.start()
            text=r['text'] if pos<460 else r['text'][pos-220:pos+260]
            queries.append(dict(r,index=i,full_text=r["text"],text=text[:500],topic=k,query=text))
    file=ROOT/'expanded_vectors.json'
    vec=read(file) if file.exists() else {}
    vec.update(read(ROOT/'vectors.json'))
    todo=sorted({r['query'] for r in queries}-vec.keys(),key=len)
    print(len(queries),len(todo),Counter(x['topic'] for x in queries),flush=True)
    if not complete:return queries,vec
    for j in range(0,len(todo),32):
        batch=todo[j:j+32]
        vec.update(zip(batch,encode(batch,cpu=True),strict=True))
        dump(file,vec)
        print('encoded',j+len(batch),flush=True)
    return queries,vec


from cross_platform import search
from pulse_metrics import bm25
from html import escape
from pathlib import Path
ALL={**RULES,**NEW}

def evaluate(complete=False):
    queries,vec=prepare(complete)
    rows=read(ROOT/'Backloggd_Analysis.json')
    pairs=[r for r in rows if r['match']]
    log=[]
    with psycopg.connect(local_uri(),options='-c default_transaction_read_only=on') as db:
        parts=db.execute("""select p.game,b.frag,p.url,p.t from posts p join bge_parts b on p.id=b.pid
            where p.src='steam' and p.t>=%s and p.t<%s and b.model='bge' order by p.id,b.seq""",(START,END)).fetchall()
        for r in queries:
            k=r['topic']
            terms=NEW[k][0]
            eligible=[p for p in parts if p[0]==r['game'] and re.search(terms,p[1][:500],re.I)]
            scores=bm25(r['text'],[p[1] for p in eligible])
            lex=None
            if scores and max(scores)>0:
                _,frag,url,t=eligible[scores.index(max(scores))]
                lex=dict(text=redact(frag),url=url,date=datetime.fromtimestamp(t,timezone.utc).date().isoformat())
            v=vec.get(r.pop('query'))
            match=search(db,r,v,{k:NEW[k]}) if v else None
            r.pop("full_text",None)
            log.append(dict(**r,lexical=lex,encoded=bool(v),match=match))
            if match:
                r['match']=match
                r['agent']=draft(r,rules=ALL)
                pairs.append(r)
    dump(ROOT/'Expanded_pairs.json',pairs)
    dump(ROOT/'Expanded_eval.json',log)
    print(len(set(r['index'] for r in queries)),len(set(r['index'] for r in pairs)),len(set(r['match']['url'] for r in pairs)))
    for k in ALL:
        a=[r for r in log if r['topic']==k]
        b=[r for r in pairs if r['match']['topic']==k]
        print(k,len(a),sum(bool(r['lexical']) for r in a),sum(r['encoded'] for r in a),len(b),Counter(period(r['date']) for r in b))
        for r in b:
            if k in NEW:print(r['index'],r['date'],r['text'][:50],r['match']['text'][:55])
    return pairs,log

if __name__=='__main__':
    import sys
    os.environ.update(LANGCHAIN_TRACING_V2='false',LANGSMITH_TRACING='false',OTEL_SDK_DISABLED='true')
    evaluate('--complete' in sys.argv)
