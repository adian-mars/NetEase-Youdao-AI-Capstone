"""Copy only collected source records and coverage logs to local GamePulse."""
import sqlite3
from contextlib import closing
from pathlib import Path

import psycopg
from start_db import local_uri


def main():
    source = Path(__file__).with_name("verified.db").resolve().as_uri()
    with closing(sqlite3.connect(source+"?mode=ro", uri=True)) as src:
        src.execute("begin")
        posts = src.execute("select id,game,src,t,u,lang,body,url,rev from posts").fetchall()
        runs = src.execute("select distinct game,src,start,stop,n,status from runs").fetchall()
    if not posts or any("example.invalid" in p[7] for p in posts):
        raise ValueError("Empty or synthetic source")
    with psycopg.connect(local_uri()) as conn:
        conn.execute("lock table posts,runs in share row exclusive mode")
        with conn.cursor() as cur:
            cur.executemany("insert into posts(id,game,src,t,u,lang,body,url,rev) "
                            "values(%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict(id) do nothing",posts)
            added=cur.rowcount
            cur.executemany("insert into runs(game,src,start,stop,n,status) "
                            "select %s,%s,%s,%s,%s,%s where not exists "
                            "(select 1 from runs where (game,src,start,stop,n,status)=(%s,%s,%s,%s,%s,%s))",
                            [row+row for row in runs])
            logs=cur.rowcount
            saved=set(cur.execute("select id,game,src,t,u,lang,body,url,rev from posts where id=any(%s)",
                                  ([p[0] for p in posts],)).fetchall())
            if saved!=set(posts):
                raise ValueError("Existing rows differ. Rolling back without overwriting.")
    print("Verified",len(posts),"new posts",added,"new logs",logs)


if __name__=="__main__":
    main()
