"""Replay the frozen seven-day baseline using only local files and loopback PostgreSQL."""
import os
import sys
import re
from contextlib import closing


def guard(event,args):
    if event in ("urllib.Request","socket.sendto","os.system","socket.gethostbyname"):
        raise PermissionError("Offline replay")
    if event=="socket.connect" and args[1]!=("127.0.0.1",55432):
        raise PermissionError("Local database only")
    if event=="socket.getaddrinfo" and args[0]!="127.0.0.1":
        raise PermissionError("No external lookup")


if __name__=="__main__":
    sys.addaudithook(guard)
    os.environ.update(OTEL_SDK_DISABLED="true",HF_HUB_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1",DO_NOT_TRACK="1")

from engine import PG,H,pack,topic,digest,analyze,promotion
from gpu_bridge import encode
from start_db import local_uri
from compare_bge import verify_vectors


def redact(s):
    return re.sub(r"https?://\S+|\S+@\S+|@\w+|\d{7,}","[redacted]",s,flags=re.I)


def choose(rows,key):
    if not rows or rows[0][1]<.70:
        return key
    if rows[0][1]<.84 or len(rows)>1 and rows[0][1]-rows[1][1]<.04:
        return ""
    return rows[0][0]


def replay(db):
    end=db.execute("select max(stop) from runs where status='ok' and src in ('steam','sky')").fetchone()[0]//H*H
    start=end-7*86400
    for game in ("1203220","2767030"):
        rows=db.execute("""select p.id,a.seq,a.frag,p.rev from parts a join posts p on p.id=a.pid
          left join bge_parts b on b.pid=a.pid and b.seq=a.seq
          where p.game=? and p.t>=? and p.t<? and b.pid is null order by p.t,p.id,a.seq""",
          (game,start,end)).fetchall()
        db.commit()
        print(game,"pending",len(rows),flush=True)
        if rows:
            vectors=encode([redact(r[2]) for r in rows])
            print(game,"encoded",len(vectors),flush=True)
            for i,((pid,seq,frag,rev),v) in enumerate(zip(rows,vectors,strict=True),1):
                if db.execute("select rev from posts where id=? for share",(pid,)).fetchone()!=(rev,):
                    raise RuntimeError("Source revised during replay")
                k=topic(frag,"bge")
                vec=pack(v)
                nearest=db.execute("""select eid,max(1-(vec <=> ?::vector)) as similarity from (
                  select eid,vec,row_number() over(partition by eid order by p.t desc,p.id desc,b.seq desc) rn
                  from bge_parts b join posts p on p.id=b.pid where p.game=? and p.t>=? and p.t<?
                  and topic=? and eid<>'' and model='bge') recent where rn<=5
                  group by eid order by similarity desc,eid limit 2""",(vec,game,start,end,k)).fetchall()
                eid=choose(nearest,digest(game+pid+str(seq)+"bge"))
                db.execute("insert into bge_parts values(?,?,?,?,?,?,?)",(pid,seq,k,vec,"bge",eid,frag))
                if i%250==0 or i==len(rows):
                    verify_vectors(db,game,end)
                    db.commit()
                    print(game,"checked and committed",i,flush=True)
        expected=db.execute("""select count(*) from parts a join posts p on a.pid=p.id
            where game=? and t>=? and t<?""",(game,start,end)).fetchone()[0]
        actual,posts=verify_vectors(db,game,end)
        if expected!=actual:
            raise ValueError("Segment count mismatch")
        print(game,"validated",actual,"posts",posts,flush=True)


if __name__=="__main__":
    with closing(PG(local_uri())) as db:
        replay(db)
