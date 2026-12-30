"""Development-only topic-pair diagnostics. No model calls or writes to source tables."""
import csv
from pathlib import Path
from contextlib import closing
from engine import PG,digest
from start_db import local_uri


def pairs(db):
    db.execute("create temporary table if not exists pair_labels(pid text,seq integer,gold text,primary key(pid,seq)) on commit drop")
    db.execute("delete from pair_labels")
    with Path(__file__).with_name("development_cases.csv").open(encoding="utf8") as f:
        for item in csv.DictReader(f):
            key=(item["pid"],int(item["seq"]))
            row=db.execute("select frag from bge_parts where pid=? and seq=?",key).fetchone()
            if row and digest(row[0])==item["hash"]:
                db.execute("insert into pair_labels values(?,?,?)",(*key,item["ai_review"]))
    return db.execute("""with examples as (
        select p.game,p.lang,g.pid,g.seq,g.gold,b.vec,b.eid,b.topic,a.eid as base,r.eid as improved
        from pair_labels g join bge_parts b using(pid,seq) join parts a using(pid,seq)
        join refined_parts r using(pid,seq) join posts p on p.id=g.pid)
        select l.gold<>'' and l.gold=h.gold,1-(l.vec<=>h.vec),
        l.topic<>'' and l.topic=h.topic,l.eid<>'' and l.eid=h.eid,
        l.base<>'' and l.base=h.base,l.improved<>'' and l.improved=h.improved,l.lang<>h.lang
        from examples l join examples h on l.pid<h.pid and l.game=h.game""").fetchall()


def metrics(rows,rule):
    tp=fp=fn=0
    for r in rows:
        positive=rule(r)
        tp+=int(positive and r[0])
        fp+=int(positive and not r[0])
        fn+=int(not positive and r[0])
    return dict(tp=tp,fp=fp,fn=fn,precision=round(tp/(tp+fp),3) if tp+fp else None,
                recall=round(tp/(tp+fn),3) if tp+fn else None,
                f1=round(2*tp/(2*tp+fp+fn),3) if 2*tp+fp+fn else None)


def compare(rows):
    for i,name in [(4,"local"),(5,"refined"),(3,"bge")]:
        yield name,metrics(rows,lambda r:r[i])
    for j in range(50,91,5):
        yield f"cosine-{j}",metrics(rows,lambda r:r[1]>=j/100)
        yield f"gate-{j}",metrics(rows,lambda r:r[2] and r[1]>=j/100)


if __name__=="__main__":
    with closing(PG(local_uri())) as db:
        rows=pairs(db)
        print("labels",db.execute("select count(*) from pair_labels").fetchone()[0],"pairs",len(rows))
        for name,m in compare(rows):
            print(name,m)
