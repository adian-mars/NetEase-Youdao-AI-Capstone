"""Bounded public Jetstream sample. Keep only matching posts for local review."""
import asyncio,json,re,time,sys,argparse
from pathlib import Path
from datetime import datetime,timezone
from engine import promotion
from sky_import import parse
from sources import GAMES
ROOT=Path(__file__).resolve().parent/"exports"/"sources"
HOST="jetstream2.us-west.bsky.network"
COL="app.bsky.feed.post"
def games(text):
    norm=re.sub(r"[\W_]","",text.casefold())
    return [game for game,aliases in GAMES.items() if any(re.sub(r"[\W_]","",a.casefold()) in norm for a in aliases)]

def process(event,posts):
    if event.get("kind")!="commit":return
    c=event["commit"]
    if c.get("collection")!=COL:return
    uri=f"at://{event['did']}/{COL}/{c['rkey']}"
    posts.pop(uri,None)
    if c['operation'] not in ('create','update'):return
    r=c['record']
    body=r.get('text','')
    if not games(body) or promotion('sky',body):return
    posts[uri]=dict(uri=uri,record={k:r[k] for k in ('text','langs','createdAt') if k in r})
async def capture(seconds,lookback):
    import websockets
    url=f"wss://{HOST}/subscribe?wantedCollections={COL}"
    if lookback:url+=f"&cursor={int((time.time()-lookback)*1000000)}"
    posts={}
    start=time.monotonic()
    report=dict(host=HOST,requested_seconds=seconds,lookback=lookback,events=0,first=None,last=None,complete=False)
    try:
        async with websockets.connect(url,open_timeout=10,close_timeout=2) as ws:
            start=time.monotonic()
            while time.monotonic()-start<seconds and report['events']<150000:
                event=json.loads(await asyncio.wait_for(ws.recv(),timeout=12))
                if event.get('kind')!='commit':continue
                report['events']+=1
                t=event['time_us']
                if not report['first']:report['first']=t
                report['last']=t
                process(event,posts)
            report['complete']=True
    except Exception as exc:
        report['failure']=type(exc).__name__
    folder=ROOT/datetime.now(timezone.utc).strftime("jet-%Y%m%d-%H%M%S-%f")
    folder.mkdir(exist_ok=False,parents=True)
    report['duration']=round(time.monotonic()-start,1)
    report['counts']={}
    for gid in GAMES:
        payload={'posts':[r for r in posts.values() if gid in games(r['record']['text'])]}
        report['counts'][gid]=len(parse(payload,gid)[0])
        if payload['posts']:(folder/(gid+'.json')).write_text(json.dumps(payload,ensure_ascii=False),'utf8')
    (folder/'status.json').write_text(json.dumps(report,indent=2),'utf8')
    print(folder.name,report)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--seconds',type=int,default=90)
    p.add_argument('--lookback',type=int,default=0)
    a=p.parse_args()
    if not 1<=a.seconds<=600 or not 0<=a.lookback<=86400:p.error('seconds 1-600, lookback 0-86400')
    asyncio.run(capture(a.seconds,a.lookback))
