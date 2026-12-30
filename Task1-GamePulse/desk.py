"""Local editorial desk for Steam evidence. Original trial files stay immutable."""
import json, os, re, secrets, sqlite3, threading, time
from contextlib import closing
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
from discovery import expanded, EXTRA
from pulse_metrics import analytics, hybrid, window, quality
from engine import PG, REFINED, digest, pack
from start_db import local_uri
from real_trial import execute, review_cached
from deepseek_key import read_key

ROOT=Path(__file__).parent
STORE=ROOT/"desk.db"
TOKEN=secrets.token_urlsafe()
LOCK=threading.Lock()
GAMES={"1203220":"永劫无间","2767030":"漫威争锋"}
RULES={"性能优化":r"优化|帧率|显存|\b(?:fps|optimiza\w*)\b",
       "社区氛围":r"社区氛围|言语攻击|\btoxic(?:ity)?\b",
       **REFINED,"平衡性":r"平衡性|角色平衡|\bbalanc(?:e|ing)\b"}
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","testserver"])

def store():
    db=sqlite3.connect(STORE,timeout=8)
    db.execute("create table if not exists generations(id text primary key,data text)")
    db.execute("create table if not exists decisions(id text,version integer,data text,primary key(id,version))")
    db.execute("create table if not exists quota(day text primary key, calls integer)")
    return db

def reserve(n):
    from datetime import datetime,timezone,timedelta
    date=datetime.now(timezone(timedelta(hours=8))).date().isoformat()
    limit=int(os.environ.get("GP_DAILY_CALLS","30"))
    with closing(store()) as db:
        db.execute("begin immediate")
        db.execute("insert or ignore into quota values(?,0)",(date,))
        if db.execute("update quota set calls=calls+? where day=? and calls+?<=?",(n,date,n,limit)).rowcount!=1:
            raise HTTPException(429,"本日工作台调用额度不足，未发送当前方案")
        db.commit()
    return date

def identify(s):
    return next((k for k,v in RULES.items() if re.search(v,s,re.I)),None)

def candidates(db,days):
    start,end=window(db,days)
    if not end:
        return []
    rows=db.execute("""select p.game,p.id,p.rev,b.frag,b.eid,p.t,p.url,b.vec::text
        from posts p join bge_parts b on b.pid=p.id where p.src='steam' and b.model='bge'
        and p.t>=? and p.t<? and vector_dims(b.vec)=1024 and position(b.frag in p.body)>0
        order by p.game,p.id,b.frag""",(start,end)).fetchall()
    groups={}
    for game,pid,rev,text,eid,t,url,vec in rows:
        label=expanded(text,identify)
        if game not in GAMES or not label or len(text)>300:
            continue
        for group in ({eid,None} if eid else {None}):
            groups.setdefault((game,label,group),{}).setdefault(pid,(rev,text,t,url,json.loads(vec) if vec else []))
    docs=db.execute("select game,id,body,t,url from docs where t>=? and t<? order by t desc,id",(start-30*86400,end)).fetchall()
    result=[]
    covered=set()
    for (game,label,group),posts in sorted(groups.items(),key=lambda x:(not x[0][2],-len(x[1]),str(x[0]))):
        if len(posts)<3 or (not group and (game,label) in covered):
            continue
        selected=hybrid(label,posts)
        if len(selected)<3:
            continue
        covered.add((game,label))
        ev,refs,meta={},{},{}
        for i,pid in enumerate(selected,1):
            rev,text,t,url,_=posts[pid]
            k=f"P{i}"
            ev[k]={"text":text}
            refs[k]=[pid,rev]
            meta[k]=dict(t=t,url=url)
        def add(mode):
            key=digest(pack([ev,refs]))
            result.append(dict(id=key,game=GAMES[game],topic=label,count=len(posts),start=start,end=end,
                method="BGE 聚类" if group else "关键词归组",mode=mode,ev=ev.copy(),refs=refs.copy(),meta=meta.copy()))
        add("仅评论")
        for g,oid,body,t,url in docs:
            if g!=game:
                continue
            related=bool(re.search((EXTRA|RULES)[label],body[:300],re.I))
            legacy=game=="1203220" and label=="性能优化" and not related
            if not related and not legacy:
                continue
            ev["O1"]={"text":body[:300]}
            refs["O1"]=oid
            meta["O1"]=dict(t=t,url=url)
            if related or trial_path(digest(pack([ev,refs]))).exists():
                add("含公告" if related else "历史对照")
            if related:
                break
    return result

def trial_path(key):
    return ROOT/"exports"/f"trial-{key}.json"

def load_items(days):
    if days not in (7,14,30):
        raise HTTPException(422,"请选择有效时间范围")
    try:
        with closing(PG(local_uri())) as db:
            items=candidates(db,days)
    except Exception as exc:
        raise HTTPException(503,"数据库不可用，请检查 Docker 和 GamePulse 数据库") from exc
    with closing(store()) as db:
        for item in items:
            key=item["id"]
            path=trial_path(key)
            row=db.execute("select data from generations where id=?",(key,)).fetchone()
            record=json.loads(path.read_text(encoding="utf8")) if path.exists() else json.loads(row[0]) if row else None
            item.update(status="未生成",version=0,flags=[],tokens=0)
            if record:
                item["flags"]=review_cached(record,item["ev"],item["refs"])
                item.update(status="待审核",draft=record["draft"],elapsed=record.get("elapsed"),calls=len(record["usage"]),tokens=sum(u.get("total_tokens",0) for u in record["usage"]))
                history=db.execute("select data from decisions where id=? order by version desc",(key,)).fetchall()
                item["history"]=[json.loads(r[0]) for r in history]
                if history:
                    item.update(item["history"][0])
            item.pop("refs")
    return items

def lookup(days,key):
    for x in load_items(days):
        if x["id"]==key:
            return x
    raise HTTPException(409,"证据已变化，请刷新")

def authorize(token):
    if os.getenv("GP_READONLY")=="1" or not secrets.compare_digest(token,TOKEN):
        raise HTTPException(403,"请刷新页面后重试")

@app.get("/",response_class=HTMLResponse)
def home():
    return HTMLResponse((ROOT/"desk.html").read_text(encoding="utf8").replace("__TOKEN__",TOKEN),
        headers={"Cache-Control":"no-store","Content-Security-Policy":"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"})

@app.get("/analytics")
def summary(days:int=7):
    if days not in (7,14,30):
        raise HTTPException(422,"无效时间范围")
    with closing(PG(local_uri())) as db:
        report=analytics(db,days,GAMES,{k:"|".join(filter(None,(RULES.get(k),EXTRA.get(k)))) for k in (RULES|EXTRA)})
        if db.execute("select to_regclass('review_set'),to_regclass('human_review')").fetchone().count(None)==0:
            report['quality']=quality(db)
        return report

@app.get("/topics")
def topics(days:int=7):
    return load_items(days)

class Decision(BaseModel):
    status:Literal["已采纳","已驳回","待修改"]
    title:str=Field(max_length=180)
    angle:str=Field(max_length=2000)
    note:str=Field(max_length=500)
    version:int

@app.post("/review/{key}")
def review(key:str,data:Decision,days:int=7,x_token:str=Header("")):
    authorize(x_token)
    item=lookup(days,key)
    if "draft" not in item or data.version!=item["version"]:
        raise HTTPException(409,"草稿已变化，请刷新")
    if not all(v.strip() for v in (data.title,data.angle,data.note)):
        raise HTTPException(422,"标题、角度和审核意见不能为空")
    record=dict(data.model_dump(),version=data.version+1,updated=int(time.time()))
    with closing(store()) as db:
        try:
            db.execute("insert into decisions values(?,?,?)",(key,record["version"],pack(record)))
            db.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(409,"其他窗口已更新，请刷新")
    return record

@app.get("/export/{key}")
def export(key:str,days:int=7):
    x=lookup(days,key)
    if x["status"]!="已采纳":
        raise HTTPException(409,"仅能导出已采纳的选题")
    return x

class Request(BaseModel):
    ids:list[str]=Field(min_length=1,max_length=3)
    confirmed:Literal[True]

@app.post("/generate")
def generate(data:Request,days:int=7,x_token:str=Header("")):
    authorize(x_token)
    if not LOCK.acquire(False):
        raise HTTPException(409,"已有生成任务正在执行")
    try:
        for key in dict.fromkeys(data.ids):
            item=lookup(days,key)
            if "draft" in item:
                continue
            if item["mode"]=="历史对照":
                raise HTTPException(409,"历史对照仅供查看")
            if not read_key():
                raise HTTPException(400,"当前 Windows 账户未配置 DeepSeek 密钥")
            case="optimization" if item["game"]=="永劫无间" else "balance"
            date=reserve(5)
            started=time.monotonic()
            try:
                draft,usage=execute(item["ev"],case=case)
            except Exception:
                raise HTTPException(502,"生成或证据审核失败，可能已扣费。批次已停止，已保存的结果可复用。")
            with closing(store()) as db:
                db.execute("update quota set calls=calls-? where day=?",(5-len(usage),date))
                db.commit()
            with closing(PG(local_uri())) as pg:
                current=next((x for x in candidates(pg,days) if x["id"]==key),None)
            if not current:
                raise HTTPException(409,"生成期间证据已变更，未采用结果")
            record=dict(elapsed=round(time.monotonic()-started,2),refs=current["refs"],draft=draft,usage=usage,model="deepseek-flash",utc=int(time.time()))
            review_cached(record,item["ev"],current["refs"])
            with closing(store()) as db:
                db.execute("insert into generations values(?,?)",(key,pack(record)))
                db.commit()
        return {"ok":True}
    finally:
        LOCK.release()

if __name__=="__main__":
    import uvicorn, webbrowser
    os.environ.update(GP_PROVIDER="deepseek",GP_MODEL="deepseek-flash",LANGSMITH_TRACING="false",LANGCHAIN_TRACING_V2="false")
    threading.Timer(1.5,lambda:webbrowser.open("http://127.0.0.1:8786")).start()
    uvicorn.run(app,host="127.0.0.1",port=8786,access_log=False)

