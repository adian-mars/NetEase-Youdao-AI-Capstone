"""Replay the most recent successful collection window, without API calls."""
from contextlib import closing
from engine import connect,analyze,part_table,H
from sources import GAMES


def verify_vectors(db,game,end):
    rows=db.execute("""select count(*), count(distinct b.pid), count(*) filter
        (where vector_dims(b.vec)<>1024 or b.vec is null or abs(vector_norm(b.vec)-1)>0.001)
        from bge_parts b join posts p on b.pid=p.id where p.game=? and p.t>=? and p.t<?""",
        (game,end-7*86400,end)).fetchone()
    if not rows[0] or rows[2]:
        raise ValueError(f"{game}: missing or invalid vectors: {rows}")
    return rows[:2]


def compare(db):
    stop=db.execute("select max(stop) from runs where status='ok' and src in ('steam','sky')").fetchone()[0]
    if not stop:
        raise RuntimeError("No completed source window")
    end=stop//H*H
    print("UTC cutoff",end)
    for game in GAMES:
        for model in ("local","refined","bge"):
            events=analyze(db,game,end,model)
            stats=db.execute(f"""select count(*),count(distinct nullif(eid,'')),
                sum(case when eid='' then 1 else 0 end) from {part_table(model)}
                join posts on posts.id=pid where game=? and t>=? and t<? and model=?""",
                (game,end-7*86400,end,model)).fetchone()
            print(game,model,"segments / clusters / unassigned",stats,"24h candidates",len(events))
            if model=="bge":
                print(game,"validated 1024D segments / source posts",verify_vectors(db,game,end))


if __name__=="__main__":
    from gpu_bridge import encode
    from engine import dot
    a,b,c=encode(["排位排队时间太长","The ranked queue takes too long","The shop skins are expensive"])
    pos,neg=dot(a,b),dot(a,c)
    print("Cross-language smoke test",pos,neg)
    if pos<=neg:
        raise RuntimeError("Check embedding model before writing to database")
    with closing(connect("postgres")) as db:
        compare(db)
