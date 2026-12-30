"""Read-only evidence of follow-up batches. No network requests except local PostgreSQL."""
from datetime import datetime,timezone
from pathlib import Path
from sources import GAMES
import json

def inspect(db,pg=False):
    table=db.execute("select to_regclass('sync_counts')" if pg else
        "select name from sqlite_master where type='table' and name='sync_counts'").fetchone()
    counts={}
    if table and table[0]:
        counts={(g,s,t):dict(received=n,added=a,edited=e,unchanged=u,fresh=f)
                for g,s,t,n,a,e,u,f in db.execute("select * from sync_counts").fetchall()}
    out=[]
    for game in GAMES:
        for src in ('steam','sky','edits'):
            rows=db.execute("select stop,status from runs where game=? and src=? order by stop",(game,src)).fetchall()
            ok=[t for t,status in rows if status=='ok']
            metrics=[counts[game,src,t] for t in ok if (game,src,t) in counts]
            fresh=sum(x['fresh'] or 0 for x in metrics)
            out.append(dict(game=game,source=src,successful=len(ok),failed=len(rows)-len(ok),
                last_ok=datetime.fromtimestamp(ok[-1],timezone.utc).isoformat() if ok else None,
                last_batch=counts.get((game,src,ok[-1])) if ok else None,
                new_since_previous=fresh if any(x['fresh'] is not None for x in metrics) else None,
                verified=src!='edits' and len(set(ok))>=2 and fresh>0))
    return out

if __name__=='__main__':
    from engine import PG
    from start_db import local_uri
    from contextlib import closing
    import sys,sqlite3
    if len(sys.argv)>1:
        with closing(sqlite3.connect(Path(sys.argv[1]).resolve().as_uri()+'?mode=ro',uri=True)) as db:
            rows=inspect(db)
    else:
        import psycopg
        with psycopg.connect(local_uri(),options='-c default_transaction_read_only=on') as conn:
            db=PG.__new__(PG)
            db.conn=conn
            rows=inspect(db,True)
    dest=Path(__file__).parent/'exports'/'sync_audit.json'
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(rows,indent=2),'utf8')
    for r in rows:
        print(r['game'],r['source'],r['successful'],'OK',r['failed'],'failed',r['new_since_previous'],'fresh',r['verified'])
