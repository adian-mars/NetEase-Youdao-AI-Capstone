import hashlib
import json
import math
import os
import re
import sqlite3
import unicodedata
from collections import Counter

H = 3600
SCHEMA = """
create table if not exists runs(game text,src text,start bigint,stop bigint,n int,status text);
create table if not exists posts(id text primary key,game text,src text,t bigint,u bigint,lang text,body text,url text,rev text);
create index if not exists time_idx on posts(game,t);
create table if not exists docs(id text primary key,game text,t bigint,body text,url text);
create table if not exists parts(pid text,seq int,topic text,vec text,model text,eid text,frag text,primary key(pid,seq));
create index if not exists event_idx on parts(eid);
create table if not exists snapshots(eid text,t bigint,data text,primary key(eid,t));
create table if not exists drafts(id text primary key,eid text,version text,data text,status text);
create table if not exists audit(id text,t bigint,action text,note text);
create table if not exists labels(pid text primary key,rev text,event text,mood text,need text);
"""
SCHEMA += "\ncreate table if not exists bge_parts(pid text,seq int,topic text,vec text,model text,eid text,frag text,primary key(pid,seq));"
SCHEMA += "\ncreate table if not exists refined_parts(pid text,seq int,topic text,vec text,model text,eid text,frag text,primary key(pid,seq));"
class PG:
    def __init__(self, uri):
        import psycopg
        self.conn = psycopg.connect(uri)
        self.conn.execute("create extension if not exists vector")
    def execute(self, sql, args=()):
        return self.conn.execute(sql.replace("?", "%s"), args)
    def __getattr__(self, name):
        return getattr(self.conn,name)


def connect(path):
    if path=="postgres":
        from start_db import local_uri
        db = PG(os.environ.get("GP_POSTGRES") or local_uri())
    else:
        db = sqlite3.connect(path,timeout=30)
    for s in SCHEMA.strip().rstrip(";").split(";"):
        db.execute(s.replace("vec text","vec vector") if isinstance(db,PG) else s)
    db.commit()
    return db


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()[:20]


def pack(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True)


def ingest(db,game,src,row):
    key,t,u,lang,body,url = row
    pid = digest(game+":"+src+":"+key)
    body = " ".join(unicodedata.normalize("NFKC",body).split())
    if not body:
        return 0
    rev = digest(pack([body,lang,url]))
    old = db.execute("select rev,u from posts where id=?",(pid,)).fetchone()
    if old and (old[0]==rev or u<old[1]):
        if u>old[1]:
            db.execute("update posts set u=? where id=?",(u,pid))
        return 0
    db.execute("delete from parts where pid=?",(pid,))
    db.execute("delete from bge_parts where pid=?",(pid,))
    db.execute("delete from refined_parts where pid=?",(pid,))
    db.execute("delete from posts where id=?",(pid,))
    db.execute("insert into posts values(?,?,?,?,?,?,?,?,?)",(pid,game,src,t,u,lang,body,url,rev))
    return 1


TOPICS = {
    "排队等待":r"queue|queu?ing|waiting|wait time|find a match|排队|排位等|等待|匹配太慢|匹配时间",
    "对局公平":r"unfair|stronger|one.sided|balance[d]? match|matchmaking|匹配机制|实力差|不公平|碾压",
    "机器人":r"\bbots?\b|人机|机器人",
    "网络延迟":r"\blag|latency|ping|延迟|卡顿|掉线",
    "游戏崩溃":r"crash|freez|闪退|崩溃",
    "付费定价":r"price|expensive|cost|价格|定价|太贵",
    "作弊":r"cheat|hacker|外挂|作弊"
}


REFINED = {
    "游戏崩溃":r"\bcrash(?:es|ing|ed)?\b(?! down)|\bfreez(?:es?|ing)\b|闪退|崩溃",
    "网络延迟":r"\blag(?:g+|gy|ging|s|ged)?\b|\blatency\b|\bping\b(?! other players)|延迟|卡顿|掉线",
    "排队等待":r"\b(?:queue|queu?ing|waiting)\b.{0,40}(?:long|forever|delay|minutes?|hours?|takes|time\b)|\bwait times?\b|find a match|排队|排位等|匹配太慢|匹配时间|排不到人",
    "对局公平":r"\bmatchmaking\b(?! bans?)|unfair (?:match|team|opponent)|stronger (?:players|opponents)|one.sided|balanced? match|匹配机制|实力差|不公平的匹配|碾压|eomm\b",
    "机器人":r"(?<!heal )\bbots?\b(?! to review)|人机(?!客服|回复|审核)|机器人(?!客服|回复|审核)",
    "付费定价":r"\b(?:prices?|pricing|expensive|costs? (?:of|\d))\b|价格|定价|太贵",
    "作弊":r"\b(?:anti-?)?cheat(?:er|ers|ing|s)?\b|\bhackers?\b|外挂|作弊"
}


def topic(text,model="local"):
    rules=TOPICS if model=="local" else REFINED
    return next((k for k,v in rules.items() if re.search(v,text,re.I)),"")


def mood(s):
    neg = bool(re.search("差|慢|久|糟|太贵|卡顿|不公平|bad|terrible|awful|forever|too long|unfair|hate|broken",s,re.I))
    pos = bool(re.search("喜欢|好评|很快|良好|love|great|excellent|amazing",s,re.I))
    return ("未知","正面","负面","混合")[2*neg+pos]


def part_table(model):
    return {"local":"parts","refined":"refined_parts","bge":"bge_parts"}[model]


def embed(texts,model):
    if model=="bge":
        from gpu_bridge import encode
        return encode(texts)
    # Transparent offline baseline: bilingual concept dimensions and hashed character bigrams.
    out=[]
    for s in texts:
        v=[0.0]*256
        k=topic(s,model)
        if k:
            v[list(TOPICS).index(k)]=24
        s=re.sub(r"\W","",s.lower())
        for i in range(min(len(s)-1,80)):
            v[10+int(digest(s[i:i+2]),16)%246]+=1
        norm=math.sqrt(sum(x*x for x in v)) or 1
        out.append([x/norm for x in v])
    return out


def dot(a,b):
    return sum(x*y for x,y in zip(a,b,strict=True))


def promotion(src,body):
    return src=="sky" and bool(re.search(
        r"twitch\.tv/|youtube\.com/live/|#twitchdrops\b|#varietystreamer\b|🔴\s*live",body,re.I))


def assign(db,game,end,model):
    # Incremental assignment to persistent events, with a seven-day activity gate.
    groups={}
    table=part_table(model)
    for eid,k,vec,t in db.execute(f"""select eid,topic,vec,t from {table} join posts on pid=id
        where game=? and t>=? and t<? and model=? and eid<>''""",(game,end-7*86400,end,model)):
        groups.setdefault(eid,(k,[]))[1].append(json.loads(vec))
    pending=[]
    for pid,s,src in db.execute(f"""select id,body,src from posts where game=? and t>=? and t<?
        and not exists(select 1 from {table} where pid=id and model=?) order by t,id""",
        (game,end-7*86400,end,model)):
        if promotion(src,s):
            continue
        for i,f in enumerate(re.split(r"[。！？!?;\n]|(?<=\.)\s+",s)):
            if len(f.strip())>=2:
                pending.append((pid,i,f.strip()))
    if not pending:
        return
    for (pid,i,f),v in zip(pending,embed([x[2] for x in pending],model),strict=True):
        k=topic(f,model)
        if model!="bge" and not k:
            # No reliable semantic match outside the offline vocabulary.
            db.execute(f"insert into {table} values(?,?,?,?,?,?,?)",(pid,i,k,pack(v),model,"",f))
            continue
        candidates=sorted(((max(dot(v,z) for z in vs[-5:]),e)
                           for e,(a,vs) in groups.items() if k==a),reverse=True)
        score,eid=candidates[0] if candidates else (0,"")
        if score<.70:
            eid=digest(game+pid+str(i)+model)
        elif score<.84 or (len(candidates)>1 and score-candidates[1][0]<.04):
            eid=""
        if eid:
            groups.setdefault(eid,(k,[]))[1].append(v)
        db.execute(f"insert into {table} values(?,?,?,?,?,?,?)",(pid,i,k,pack(v),model,eid,f))


def covered(db,game,end):
    for src in ("steam","sky"):
        edge=end-24*H
        for start,stop in db.execute("""select start,stop from runs where game=? and src=?
            and status='ok' and stop>=? order by start""",(game,src,edge)):
            if start<=edge:
                edge=max(edge,stop)
        if edge<end:
            return False
    return True


def phase(n,p,ok,prev):
    if not ok:
        return "缺源"
    if not p and n>=3:
        return "新出现"
    if n>=8 and n-p>=5 and n>=1.5*p:
        return "上升" if prev in ("上升","上升待确认") else "上升待确认"
    if p>=8 and p-n>=5 and n<=.65*p:
        return "衰退" if prev in ("衰退","衰退待确认") else "衰退待确认"
    return "样本少" if n+p<8 else "稳定"


def analyze(db,game,end,model="local",q95=None):
    if end%H:
        raise ValueError("use full UTC hours")
    assign(db,game,end,model)
    ok=covered(db,game,end)
    groups={}
    rows=db.execute(f"""select eid,topic,id,t,src,lang,frag,url,rev from {part_table(model)} join posts on id=pid
        where game=? and t>=? and t<? and model=? and eid<>'' order by t,id,seq""",
        (game,end-24*H,end,model))
    for eid,k,pid,t,src,lang,f,url,rev in rows:
        g=groups.setdefault(eid,dict(eid=eid,game=game,topic=k or "未命名",end=end,
                                    model=model,items={},copies=0))
        items=g["items"]
        if pid in items:
            continue
        norm=re.sub(r"\W","",f.lower())
        if len(norm)>=60 and any(re.sub(r"\W","",x["text"].lower())==norm and t-x["t"]<H
                                for x in items.values()):
            g["copies"]+=1
            continue
        items[pid]=dict(t=t,src=src,lang=lang,text=f,url=url,rev=rev)
    results=[]
    for eid,g in groups.items():
        items=list(g["items"].values())
        d=len(items)
        n=sum(x["t"]>=end-6*H for x in items)
        p=sum(end-12*H<=x["t"]<end-6*H for x in items)
        sources=Counter(x["src"] for x in items)
        last=db.execute("select data from snapshots where eid=? and t=?",(eid,end-H)).fetchone()
        prev=json.loads(last[0])["phase"] if last else ""
        score=None
        if ok and q95 and q95>0:
            v=min(1,math.log1p(d)/math.log1p(q95))
            growth=min(1,max(0,(n-p)/(p+5)))
            breadth=sum(x>=2 for x in sources.values())/2
            score=round(45*v+35*growth+20*breadth,1)
        g.update(n=n,p=p,d=d,phase=phase(n,p,ok,prev),score=score,sources=sources,
                 languages=Counter(x["lang"] for x in items),moods=Counter(mood(x["text"]) for x in items))
        if model=="bge" and d>=3 and g["topic"]=="未命名":
            from cluster_audit import label
            g["topic"]=label(x["text"] for x in items)
        db.execute("""insert into snapshots values(?,?,?) on conflict(eid,t)
            do update set data=excluded.data""",(eid,end,pack(g)))
        if d>=3 and g["topic"]!="泛评价":
            results.append(g)
    db.commit()
    return sorted(results,key=lambda x:x["score"] if x["score"] is not None else x["d"],reverse=True)
