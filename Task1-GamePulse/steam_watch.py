"""Steam-only observation. No API keys, cloud model calls, or writes to the project DB."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
import time
from urllib.error import HTTPError
from sources import GAMES, STEAM, get
from engine import digest

ROOT = Path(__file__).resolve().parent / "exports" / "continuity"
INTERVAL = 1800
ROUNDS = 5

def window(game, start, stop, fetch=get):
    cursor="*"
    seen=set()
    rows={}
    for _ in range(25):
        if cursor in seen:
            raise ValueError("repeated cursor")
        seen.add(cursor)
        args=dict(appid=int(game),languages=["all"],filter=1,purchase_type=1,
                  date_range_start=start,date_range_end=stop-1,num_per_page=100,cursor=cursor)
        data=fetch(STEAM,{"input_json":json.dumps(args)})
        page=data.get("response",data)
        if not isinstance(page,dict) or ("reviews" not in page and page.get("query_summary",{}).get("num_reviews")!=0):
            raise ValueError("unexpected response")
        reviews=page.get("reviews",[])
        for review in reviews:
            t=int(review["timestamp_created"])
            if start<=t<stop and review.get("review","").strip():
                rows[digest(game+":"+str(int(review["recommendationid"])))]=t
        cursor=page.get("cursor")
        if not reviews or not cursor:
            return rows
    raise ValueError("incomplete window")

def init(db):
    db.executescript("""
    create table if not exists seen(game text,id text,primary key(game,id));
    create table if not exists batches(game text,stop integer,start integer,received integer,
    added integer,fresh integer,status text,primary key(game,stop));
    """)

def last_ok(db,g):
    return db.execute("select max(stop) from batches where game=? and status='ok'",(g,)).fetchone()[0]

def collect_once(db,game,now,fetch=get):
    last=last_ok(db,game)
    if last is not None and now-last<INTERVAL:
        return
    start=now-7200 if last is None else last-7200
    try:
        rows=window(game,start,now,fetch)
    except Exception as exc:
        message="HTTP "+str(exc.code) if isinstance(exc,HTTPError) else type(exc).__name__
        with db:
            db.execute("insert or ignore into batches values(?,?,?,null,null,null,?)",(game,now,start,message))
        return
    with db:
        added=fresh=0
        for key,t in rows.items():
            inserted=db.execute("insert or ignore into seen values(?,?)",(game,key)).rowcount
            added+=inserted
            if last is not None and t>=last:
                fresh+=inserted
        db.execute("insert into batches values(?,?,?,?,?,?,?)",
                   (game,now,start,len(rows),added,fresh if last is not None else None,"ok"))

def summary(db):
    result={}
    for game,aliases in GAMES.items():
        batches=[dict(stop_utc=datetime.fromtimestamp(t,timezone.utc).isoformat(),
                      start_utc=datetime.fromtimestamp(s,timezone.utc).isoformat(),
                      received=n,new_ids=a,new_posts=f,status=status)
                 for t,s,n,a,f,status in db.execute("select stop,start,received,added,fresh,status from batches where game=? order by stop",(game,))]
        ok=[r for r in batches if r["status"]=="ok"]
        fresh=sum(r['new_posts'] or 0 for r in ok)
        result[game]=dict(name=aliases[-1],successful=len(ok),fresh=fresh,
                          verified=len(ok)>=2 and fresh>0,batches=batches)
    return result

def save(db):
    data=summary(db)
    path=ROOT/"Steam_Update.json"
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf8")
    tmp.replace(path)
    for row in data.values():
        latest=row["batches"][-1]["status"] if row["batches"] else "等待首批"
        print(row["name"],"成功批次",row["successful"],"新增原帖",row["fresh"],
              "已验证" if row["verified"] else "待验证","最近请求",latest,flush=True)
    print("汇总文件",path,flush=True)
    return data

def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    print("GamePulse | Steam 持续更新检查。仅保留去重标识和计数，不保存评论正文。")
    print("每半小时检查一次，两个游戏均有跨批次新增后自动停止。可按 Ctrl+C 暂停。")
    with closing(sqlite3.connect(ROOT/"steam_counts.db")) as db:
        init(db)
        for i in range(ROUNDS):
            if all(x["verified"] for x in summary(db).values()):
                save(db)
                return
            now=int(time.time())
            print("第",i+1,"轮",datetime.now().strftime("%H:%M:%S"),flush=True)
            for game in GAMES:
                collect_once(db,game,now)
            data=save(db)
            if all(x["verified"] for x in data.values()):
                print("两款游戏均已观测到新评论。")
                return
            if all(x['batches'] and x['batches'][-1]['status']!='ok' for x in data.values()):
                print("两个来源请求均失败，请保留汇总以便排查。")
                return
            if i+1<ROUNDS:
                print("下一轮约在 30 分钟后。请保留窗口并保持设备唤醒。",flush=True)
                time.sleep(INTERVAL)
        print("本次观察结束。若仍有待验证项，可稍后再次运行，已保存的记录不会清空。")

if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("已暂停，下次运行将沿用已完成批次。")
