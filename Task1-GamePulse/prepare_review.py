"""Build a frozen, local-only audit sample. No API calls or automatic human labels."""
import csv
from collections import Counter
from pathlib import Path
from datetime import datetime
from contextlib import closing
from engine import H,analyze,connect,digest,promotion,topic,pack
from workflow import register

ROOT=Path(__file__).resolve().parent
CAMPAIGN="dec17-v1"
DOCS=[
("2767030","2026-12-11T09:00:00+00:00","https://www.marvelrivals.com/gameupdate/20261209/41548_1322474.html",
"赛季 11.5 更新加入德古拉，公告说明了光流特效的插帧优化与显存占用改进。"),
("2767030","2026-12-17T09:00:00+00:00","https://www.marvelrivals.com/gameupdate/20261216/41548_1323098.html",
"官方预告本次为不停服补丁，冬季活动回归。"),
("1203220","2026-12-03T23:59:59+00:00","https://www.narakathegame.com/news/update/20261123/33459_1320342.html",
"公告列出 UTC 十二月二日晚至三日的停服维护安排，并介绍征神之路英雄武田信忠的新技能。")
]

def schema(db):
    db.execute("""create table if not exists review_set(campaign text,pid text,rev text,
        split text,rank_no integer,primary key(campaign,pid),unique(campaign,rank_no))""")
    db.execute("""create table if not exists human_review(campaign text,pid text,rev text,
        event text,mood text,need text,state text,updated bigint, primary key(campaign,pid))""")
    db.commit()


def cases(db):
    data=[]
    if not (ROOT/"development_cases.csv").is_file():
        return data
    with (ROOT/"development_cases.csv").open(encoding="utf8") as f:
        for row in csv.DictReader(f):
            x=db.execute("select frag from parts where pid=? and seq=?",(row["pid"],int(row["seq"]))).fetchone()
            if x and digest(x[0])==row["hash"]:
                data.append((row["pid"],x[0],row["ai_review"]))
    return data


def sample(db,seen,stop):
    if db.execute("select count(*) from review_set where campaign=?",(CAMPAIGN,)).fetchone()[0]:
        return
    rows=db.execute("""select id,rev,game,src,lang,body,t from posts
        where t>=? and t<? and u<? and (lang in ('english','schinese','tchinese') or src='sky')
        order by t desc,id""",(stop-7*86400,stop,stop)).fetchall()
    used=set()
    pools={}
    for pid,rev,g,src,lang,s,t in rows:
        norm=" ".join(s.casefold().split())
        if promotion(src,s) or len(norm)<3 or (g,norm) in used:
            continue
        used.add((g,norm))
        pools.setdefault((g,src,lang),[]).append((pid,rev,t))
    # Independent quota per stratum. Cap the larger English pool last.
    selected=[]
    for key in sorted(pools,key=lambda k:len(pools[k])):
        pool=pools[key]
        n=min(len(pool),400-len(selected))
        hold=[r for r in pool if r[0] not in seen][:round(n*.4)]
        rest=[r for r in pool if r not in hold]
        rest.sort(key=lambda x:digest(CAMPAIGN+x[0]))
        selected.extend((pid,rev,"holdout") for pid,rev,t in hold)
        selected.extend((pid,rev,"dev") for pid,rev,t in rest[:n-len(hold)])
    selected.sort(key=lambda x:(x[2],digest(x[0]+CAMPAIGN)))
    for i,(pid,rev,split) in enumerate(selected,1):
        db.execute("insert into review_set values(?,?,?,?,?)",(CAMPAIGN,pid,rev,split,i))
    db.commit()


def report(db):
    data=cases(db)
    schema(db)
    stop=db.execute("select max(stop) from runs where status='ok' and src in ('steam','sky')").fetchone()[0]
    if not stop:
        raise ValueError("No captured data")
    sample(db,{x[0] for x in data},stop)
    for g,when,url,s in DOCS:
        if not db.execute("select id from docs where url=?",(url,)).fetchone():
            register(db,g,int(datetime.fromisoformat(when).timestamp()),url,s)
    for game in ("2767030","1203220"):
        events=analyze(db,game,stop//H*H,"refined")
        print(game,[(x["topic"],x["d"],x["phase"]) for x in events])
    for model in ("local","refined"):
        guesses=[(topic(s,model),target) for _,s,target in data]
        print(model,"AI development agreement",sum(a==b for a,b in guesses),len(guesses),
              "irrelevant hits",sum(bool(a) and not b for a,b in guesses))
    print("frozen",db.execute("""select game,split,count(*) from review_set join posts on id=pid
        where campaign=? group by game,split""",(CAMPAIGN,)).fetchall())
    print("human reviews",db.execute("select count(*) from human_review where campaign=?",(CAMPAIGN,)).fetchone()[0])


if __name__=="__main__":
    with closing(connect("postgres")) as db:
        report(db)
