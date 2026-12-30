"""Validate permitted local Bluesky search exports without requesting remote data."""
import argparse,json,re
from datetime import datetime
from pathlib import Path
from contextlib import closing
from urllib.parse import quote
from sources import GAMES
from engine import digest,ingest,promotion,PG
from start_db import local_uri

def normalize(x):
    return re.sub(r"[\W_]","",x.casefold())

def parse(payload,game):
    if not isinstance(payload.get("posts"),list):
        raise ValueError("Expected posts array")
    selected={}
    rejected=0
    for item in payload["posts"]:
        rec=item["record"]
        body=rec["text"].strip()
        uri=item["uri"]
        match=re.fullmatch(r"at://(did:[a-z0-9]+:[A-Za-z0-9._:%-]+)/app\.bsky\.feed\.post/([A-Za-z0-9._~-]+)",uri)
        stamp=datetime.fromisoformat(rec["createdAt"].replace("Z","+00:00"))
        if not match or not stamp.tzinfo or not body:
            raise ValueError("Invalid permalink, timestamp or body")
        if not any(normalize(a) in normalize(body) for a in GAMES[game]) or promotion("sky",body):
            rejected+=1
            continue
        t=int(stamp.timestamp())
        url="https://bsky.app/profile/"+quote(match[1],safe=":")+"/post/"+match[2]
        row=(uri,t,t,(rec.get("langs") or ["und"])[0],body,url)
        if uri in selected and selected[uri]!=row:
            raise ValueError("Conflicting versions in file")
        selected[uri]=row
    return list(selected.values()),rejected

def stage(db,game,rows,commit=False):
    fresh=[]
    for row in rows:
        key=digest(game+":sky:"+row[0])
        if not db.execute("select id from posts where id=?",(key,)).fetchone():
            fresh.append(row)
    if commit:
        for row in fresh:
            ingest(db,game,"sky",row)
        db.commit()
    return len(fresh)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("game",choices=GAMES)
    p.add_argument("file",type=Path)
    p.add_argument("--commit",action="store_true")
    args=p.parse_args()
    batch,excluded=parse(json.loads(args.file.read_text("utf-8-sig")),args.game)
    with closing(PG(local_uri())) as db:
        print("eligible",len(batch),"excluded",excluded,"new",stage(db,args.game,batch,args.commit),"saved",args.commit)
