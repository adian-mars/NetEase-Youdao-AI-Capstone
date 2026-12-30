import argparse
import csv
import json
import time
from pathlib import Path
from sources import GAMES,sync
from engine import H,connect,ingest,analyze,pack,topic
from workflow import register,propose,review,llm

DEMO_END=1782000000//H*H


def seed(db):
    end=DEMO_END
    db.execute("delete from runs")
    for game in GAMES:
        for src in ("steam","sky"):
            db.execute("insert into runs values(?,?,?,?,?,?)",(game,src,end-48*H,end,0,"ok"))
        for i in range(30):
            src="steam" if i%2 else "sky"
            t=end-(9 if i<8 else 3)*H+i*7
            body=["排队太久，想缩短等待时间","Ranked queue takes forever","排位等了很久","Queue too long"][i%4]
            ingest(db,game,src,(str(i),t,t,"en" if i%2 else "zh",body+f" #{i}",f"https://example.invalid/{game}/{i}"))
        for i in range(4):
            ingest(db,game,"steam",("b"+str(i),end-2*H,end-2*H,"en","Unfair matchmaking "+str(i),"https://example.invalid/other"))
        analyze(db,game,end-H)
    db.commit()


def pilot():
    with Path(__file__).with_name("pilot.csv").open(encoding="utf8") as f:
        rows=list(csv.DictReader(f))
    for r in rows:
        print(r["topic"],topic(r["excerpt"]),f'https://steamcommunity.com/app/{r["game"]}/discussions/0/{r["thread"]}/')
    print("历史片段规则分类",sum(topic(r["excerpt"])==r["topic"] for r in rows),"/",len(rows))


def main():
    p=argparse.ArgumentParser()
    p.add_argument("cmd",choices="demo pilot sync worker analyze status show propose approved rejected hold export doc label sample".split())
    p.add_argument("--db",default="live.db")
    p.add_argument("--id")
    p.add_argument("--note",default="")
    p.add_argument("--url")
    p.add_argument("--game",choices=list(GAMES))
    p.add_argument("--time",type=int)
    p.add_argument("--model",choices=["local","refined","bge"],default="local")
    p.add_argument("--ai",action="store_true")
    p.add_argument("--q95",type=int)
    a=p.parse_args()
    if a.cmd=="pilot":
        return pilot()
    if a.cmd=="demo":
        db=connect("demo.db")
        print("合成模拟 / 非实时 / 规则基线")
        seed(db)
        for game in GAMES:
            for g in analyze(db,game,DEMO_END,q95=100):
                print(game,g["topic"],g["n"],g["p"],g["phase"],g["score"])
                print("draft",propose(db,g))
        return
    if a.cmd in ("sync","worker") and Path(a.db).name=="demo.db":
        p.error("demo database reserved")
    db=connect(a.db)
    if a.cmd in ("sync","worker","analyze"):
        while True:
            now=int(time.time())
            if a.cmd!="analyze":
                sync(db,now)
            for game in GAMES:
                for g in analyze(db,game,now//H*H,a.model,a.q95):
                    print(pack({k:v for k,v in g.items() if k!="items"}))
            if a.cmd!="worker":
                return
            time.sleep(1800)
    elif a.cmd=="doc":
        if not a.time or not a.game or not a.url:
            p.error("need --game --time --url --note")
        register(db,a.game,a.time,a.url,a.note)
    elif a.cmd=="status":
        for row in db.execute("select * from runs order by stop desc limit 20"):
            print(row)
        for row in db.execute("select game,src,lang,count(*) from posts group by game,src,lang"):
            print(row)
        for row in db.execute("select id,eid,status from drafts"):
            print(row)
    elif a.cmd=="sample":
        for row in db.execute("""select id,game,src,lang,body,url from posts where not exists
          (select 1 from labels where pid=id and labels.rev=posts.rev) order by random() limit 30"""):
            print(pack(row))
    elif a.cmd=="label":
        event,mood,need=a.note.split("|",2)
        db.execute("""insert into labels select id,rev,?,?,? from posts where id=?
          on conflict(pid) do update set rev=excluded.rev,event=excluded.event,mood=excluded.mood,need=excluded.need""",(event,mood,need,a.id))
        db.commit()
    elif a.cmd=="show":
        print(json.dumps(json.loads(db.execute("select data from drafts where id=?",(a.id,)).fetchone()[0]),ensure_ascii=False,indent=2))
    elif a.cmd=="propose":
        g=json.loads(db.execute("select data from snapshots where eid=? order by t desc limit 1",(a.id,)).fetchone()[0])
        print(propose(db,g,llm if a.ai else None))
    else:
        print(pack(review(db,a.id,a.cmd,a.note)))


if __name__=="__main__":
    main()
