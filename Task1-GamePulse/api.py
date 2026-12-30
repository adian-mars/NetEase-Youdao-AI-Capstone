"""Read-only local inspection prototype."""
import os
import json
from contextlib import closing
from fastapi import FastAPI,HTTPException
from engine import connect

app=FastAPI(title="GamePulse · 本机预览")
path=os.getenv("GP_DB","live.db")


@app.get("/events")
def events():
    with closing(connect(path)) as db:
        rows=db.execute("select data from snapshots where t=(select max(t) from snapshots)")
        source="postgres" if path=="postgres" else ("demo" if path.endswith("demo.db") else "local")
        return {"source":source,"events":[{k:v for k,v in json.loads(r[0]).items() if k!="items"}
                                        for r in rows if json.loads(r[0])["d"]>=3 and json.loads(r[0])["topic"]!="泛评价"]}


@app.get("/events/{eid}")
def detail(eid:str):
    with closing(connect(path)) as db:
        row=db.execute("select data from snapshots where eid=? order by t desc limit 1",(eid,)).fetchone()
        if not row:
            raise HTTPException(404)
        return json.loads(row[0])
