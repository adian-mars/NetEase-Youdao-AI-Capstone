"""Local blind annotation, revision-checked writes and human-only scoring."""
from collections import Counter,defaultdict
from contextlib import closing
from itertools import combinations
import time
import secrets
from pathlib import Path
from fastapi import FastAPI,HTTPException,Header
from fastapi.responses import HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel,Field
from engine import connect,part_table,mood
from prepare_review import CAMPAIGN

app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["localhost","127.0.0.1","testserver"])
TOKEN=secrets.token_urlsafe()
MOODS=("正面","负面","中性","混合","未知")
STATES=("单一话题","多话题","无关","无法判断")
BASE=""" from review_set r join posts p on p.id=r.pid and p.rev=r.rev
 left join human_review h on h.pid=r.pid and h.rev=r.rev and r.campaign=h.campaign
 where r.campaign=? """


class Label(BaseModel):
    rev:str
    state:str
    mood:str
    event:str=Field(max_length=100)
    need:str=Field(max_length=250)
    updated:int=0


def save(db,n,x,*,commit=True):
    if x.state not in STATES or x.mood not in MOODS:
        raise HTTPException(422,"标签非法")
    if x.state=="单一话题" and not x.event.strip():
        raise HTTPException(422,"请填写事件名称")
    row=db.execute("select r.pid,r.rev,coalesce(h.updated,0)"+BASE+" and r.rank_no=?",(CAMPAIGN,n)).fetchone()
    if not row or row[1]!=x.rev or row[2]!=x.updated:
        raise HTTPException(409,"记录已变更，请刷新")
    result=db.execute("""insert into human_review values(?,?,?,?,?,?,?,?)
        on conflict(campaign,pid) do update set event=excluded.event,mood=excluded.mood,
        need=excluded.need,state=excluded.state,updated=excluded.updated
        where human_review.updated=? and human_review.rev=excluded.rev""",
        (CAMPAIGN,row[0],x.rev,x.event.strip(),x.mood,x.need.strip(),x.state,time.time_ns()//1000,x.updated))
    if result.rowcount!=1:
        if commit:
            db.rollback()
        raise HTTPException(409,"标签已更新")
    if commit:
        db.commit()


@app.get("/",response_class=HTMLResponse)
def home():
    html=Path(__file__).with_name("review.html").read_text(encoding="utf8")
    return HTMLResponse(html.replace("__TOKEN__",TOKEN),headers={"Cache-Control":"no-store",
        "Content-Security-Policy":"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'"})


@app.get("/item/{n}")
def item(n:int):
    with closing(connect("postgres")) as db:
        total,done=db.execute("select count(*),count(h.pid)"+BASE,(CAMPAIGN,)).fetchone()
        fields="n rev game src lang body url split state mood event need updated".split()
        row=db.execute("""select r.rank_no,r.rev,p.game,p.src,p.lang,p.body,p.url,r.split,
                 h.state,h.mood,h.event,h.need,h.updated"""+BASE+
                 (" and r.rank_no=?" if n else " and h.pid is null order by r.rank_no limit 1"),
                 (CAMPAIGN,n) if n else (CAMPAIGN,)).fetchone()
        return dict(total=total,done=done,item=dict(zip(fields,row)) if row else None)


@app.get("/cases",response_class=HTMLResponse)
def cases():
    return Path(__file__).with_name("cases.html").read_text(encoding="utf8")


@app.get("/case-data")
def case_data():
    from casebook import casebook
    with closing(connect("postgres")) as db:
        return casebook(db)


@app.post("/item/{n}")
def write(n:int,x:Label,x_token:str=Header("")):
    if not secrets.compare_digest(x_token,TOKEN):
        raise HTTPException(403)
    with closing(connect("postgres")) as db:
        save(db,n,x)
    return {"saved":True}


def score(db,split,model):
    if split not in ("dev","holdout"):
        raise HTTPException(400)
    table=part_table(model)
    rows=db.execute("select p.id,p.game,h.event,h.mood,p.body"+BASE+
        " and r.split=? and h.state='单一话题'",(CAMPAIGN,split)).fetchall()
    mapping=defaultdict(set)
    for pid,eid in db.execute(f"""select distinct a.pid,a.eid from {table} a join review_set r on r.pid=a.pid
        where r.campaign=? and r.split=? and a.eid<>''""",(CAMPAIGN,split)):
        mapping[pid].add(eid)
    tp=fp=fn=0
    for a,b in combinations(rows,2):
        if a[1]!=b[1]:
            continue
        same=a[2]==b[2]
        pred=bool(mapping[a[0]] & mapping[b[0]])
        tp+=same and pred
        fp+=not same and pred
        fn+=same and not pred
    pairs=2*tp+fp+fn
    covered=sum(bool(mapping[r[0]]) for r in rows)
    sentiments=[(r[3],mood(r[4])) for r in rows]
    labels={a for a,_ in sentiments}
    scores=[2*sum(a==b==c for a,b in sentiments)/sum(int(a==c)+int(b==c) for a,b in sentiments) for c in labels]
    return dict(eligible=len(rows),covered=covered,tp=tp,fp=fp,fn=fn,
                pair_f1=round(2*tp/pairs,4) if covered and tp+fn else None,
                rule_mood_f1=round(sum(scores)/len(scores),4) if scores else None)


@app.get("/scores")
def scores():
    with closing(connect("postgres")) as db:
        return {s:{m:score(db,s,m) for m in ("local","refined","bge")} for s in ("dev","holdout")}


if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8765,access_log=False)
