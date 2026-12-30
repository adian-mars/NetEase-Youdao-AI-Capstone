"""Statistics count a post once per topic and never infer coverage from silence."""
import math,re
from collections import Counter,defaultdict
from datetime import datetime,timezone
from engine import mood,promotion

DAY=86400

def window(db,days):
    latest=db.execute("select max(p.t) from posts p join bge_parts b on b.pid=p.id where p.src='steam' and b.model='bge'").fetchone()[0]
    if latest is None:
        return 0,0
    end=(latest//DAY+1)*DAY
    if 1796889600<=latest<1797494400:
        end=1797494400
    return end-days*DAY,end

def measure(rows,start,days,rules):
    sources=Counter()
    sentiment=Counter()
    langs=Counter()
    totals=[0]*days
    groups=defaultdict(lambda:[0]*days)
    platforms=defaultdict(Counter)
    excluded=matched=0
    for t,src,lang,body in rows:
        i=(t-start)//DAY
        if not 0<=i<days:
            continue
        if promotion(src,body):
            excluded+=1
            continue
        totals[i]+=1
        sources[src]+=1
        langs[lang]+=1
        sentiment[mood(body)]+=1
        hits=[k for k,v in rules.items() if re.search(v,body,re.I)]
        matched+=bool(hits)
        for k in hits:
            groups[k][i]+=1
            platforms[k][src]+=1
    topics=[dict(name=k,n=sum(v),series=v,sources=platforms[k]) for k,v in groups.items()]
    topics.sort(key=lambda x:(-x["n"],x["name"]))
    return dict(total=sum(totals),series=totals,sources=sources,topics=topics,moods=sentiment,
                langs=langs,excluded=excluded,matched=matched)

def history(series,coverage):
    from engine import phase
    out=[]
    for i,count in enumerate(series):
        if i==0 or not coverage[i] or not coverage[i-1]:
            out.append("覆盖不足")
        else:
            out.append(phase(count,series[i-1],True,out[-1]))
    return out

def analytics(db,days,games,rules):
    start,end=window(db,days)
    rows=db.execute("select game,t,src,lang,body from posts where t>=? and t<? and src in ('steam','sky')",(start,end)).fetchall()
    stats={name:measure([r[1:] for r in rows if r[0] in games and (not key or r[0]==key)],start,days,rules)
           for key,name in [("",""),*games.items()]}
    runs=db.execute("select game,src,start,stop,status from runs where src in ('steam','sky') order by stop desc").fetchall()
    for key,name in [("",""),*games.items()]:
        needed=[(g,s) for g in games if not key or g==key for s in ("steam","sky")]
        spans={}
        status=[]
        for g,src in needed:
            logs=[(a,b,state) for game,source,a,b,state in runs if game==g and src==source]
            spans[g,src]=sorted((a,b) for a,b,state in logs if state=="ok")
            state=logs[0][2] if logs else ""
            last=logs[0][1] if logs else None
            status.append(dict(game=games[g],source=src,status=("成功" if state=="ok" else "请求被拒绝" if "403" in state else "失败" if state else "无记录"),
              last=datetime.fromtimestamp(last,timezone.utc).strftime("%Y-%m-%d %H:%M") if last else "—"))
        def complete(windows,t):
            until=t
            for a,b in windows:
                if a<=until:
                    until=max(b,until)
            return until>=t+DAY
        for obj in [stats[name]]+stats[name]["topics"]:
            channels=set(obj["sources"])
            coverage=[all(complete(v,start+i*DAY) for (g,src),v in spans.items() if src in channels) for i in range(days)]
            obj["phases"]=history(obj["series"],coverage)
        stats[name]["runs"]=status
    return dict(stats=stats,dates=[datetime.fromtimestamp(start+i*DAY,timezone.utc).strftime("%m/%d %H:%M") for i in range(days)])

def terms(s):
    return re.findall(r"[a-z]+|[\u4e00-\u9fff]",s.lower())

def bm25(query,docs):
    counters=[Counter(terms(x)) for x in docs]
    avg=sum(sum(c.values()) for c in counters)/max(1,len(docs)) or 1
    weights={t:math.log((len(docs)+1)/(sum(t in c for c in counters)+.5)) for t in set(terms(query))}
    return [sum(w*c[t]*2.2/(c[t]+1.2*(.25+.75*sum(c.values())/avg)) for t,w in weights.items()) for c in counters]

def hybrid(label,rows):
    """Rank topic-matched snippets by BM25 and cosine to their BGE centroid."""
    if len(rows)<=6:
        return sorted(rows)
    aliases={"性能优化":"performance fps optimization","网络延迟":"latency lag ping","游戏崩溃":"crash crashes freezing",
             "机器人":"bot bots","排队等待":"queue waiting","平衡性":"balance balancing","作弊":"cheating hackers",
             "社区氛围":"toxic community","付费定价":"price cost","对局公平":"matchmaking unfair"}
    ids=sorted(rows)
    lexical=bm25(label+' '+aliases.get(label,''),[rows[k][1] for k in ids])
    vectors=[rows[k][4] for k in ids]
    center=[sum(xs) for xs in zip(*vectors)]
    dense=[sum(a*b for a,b in zip(v,center)) for v in vectors]
    scores=Counter()
    for values in (lexical,dense):
        for rank,i in enumerate(sorted(range(len(ids)),key=lambda j:-values[j]),1):
            if values[i]>0:
                scores[i]+=1/(60+rank)
    selected=[]
    used=set()
    for i in sorted(range(len(ids)),key=lambda j:(-scores[j],-rows[ids[j]][2])):
        key=re.sub(r"\W","",rows[ids[i]][1].casefold())
        if not key or key in used:
            continue
        selected.append(ids[i])
        used.add(key)
        if len(selected)==6:
            break
    return sorted(selected)
def quality(db):
    from prepare_review import cases,CAMPAIGN
    from review_app import score
    from engine import topic
    sample=cases(db)
    base={}
    for model in ("local","refined"):
        pairs=[(topic(s,model),label) for _,s,label in sample]
        base[model]=dict(hits=sum(a==b for a,b in pairs),false_hits=sum(bool(a) and not b for a,b in pairs))
    manual={}
    for split in ("dev","holdout"):
        n,done=db.execute("""select count(*),count(h.pid) from review_set r
           join posts p on p.id=r.pid and p.rev=r.rev
           left join human_review h on h.pid=r.pid and h.campaign=r.campaign and h.rev=r.rev
           where r.campaign=? and r.split=?""",(CAMPAIGN,split)).fetchone()
        manual[split]=dict(total=n,done=done)
        if n and n==done:
            manual[split]["metrics"]={m:score(db,split,m) for m in ("local","refined","bge")}
    return dict(size=len(sample),base=base,manual=manual)
