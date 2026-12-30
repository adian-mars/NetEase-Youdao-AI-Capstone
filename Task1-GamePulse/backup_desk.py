"""SQLite desk backup with integrity checking. No account secrets or PostgreSQL dump."""
from pathlib import Path
from contextlib import closing
from datetime import datetime
import sqlite3
from desk import STORE

def backup(source,dest):
    with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as src:
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.touch(exist_ok=False)
        with closing(sqlite3.connect(dest)) as target:
            src.backup(target)
            if target.execute("pragma integrity_check").fetchone()!=("ok",):
                raise ValueError("SQLite integrity check failed")
            for table in ("decisions","generations"):
                query="select count(*) from "+table
                if target.execute(query).fetchone()!=src.execute(query).fetchone():
                    raise ValueError("Source changed, please repeat backup")
if __name__=="__main__":
    out=STORE.parent/"exports"/("desk-"+datetime.now().strftime("%Y%m%d-%H%M%S")+".db")
    backup(STORE,out)
    print("Verified",out.name)
