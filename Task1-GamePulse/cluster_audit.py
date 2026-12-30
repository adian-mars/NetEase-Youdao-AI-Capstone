"""Read-only audit of common segments. Does not load models or send data."""
import re
from collections import defaultdict
from contextlib import closing
from engine import PG,part_table
from start_db import local_uri


SUBJECTS={
    "性能优化反馈":r"优化|優化|optimi[sz]",
    "对局公平":r"matchmaking|匹配机制|匹配公平",
    "游戏平衡":r"\bbalanc(?:e|ing)\b|游戏平衡|角色平衡",
    "社区氛围":r"\btoxic(?:ity)?\b|社区氛围|言语攻击",
    "竞品对比":r"overwatch|守望先锋",
}
GENERAL=r"好玩|喜欢这个游戏|\b(?:good|great|amazing|fun|funny|nice|mid|terrible|horrible|horrendous|worst|worse|addicted|yes|no|yeah|sjovt|divertido|spa[ßs]+|juego|bom)\b|(?:love|hate|like) (?:this|the) game|hate myself|not worth|waste your time|save your time|something for everyone"


def label(texts):
    texts=list(texts)
    if not texts:
        return "待人工复核"
    for name,pattern in SUBJECTS.items():
        if all(re.search(pattern,s,re.I) for s in texts):
            return name
    general=sum(bool(re.search(GENERAL,s,re.I)) and not any(
        re.search(pattern,s,re.I) for pattern in SUBJECTS.values()) for s in texts)
    if general/len(texts)>=.8:
        return "泛评价"
    return "待人工复核"


def audit(db,game):
    report={}
    for model in ("local","refined","bge"):
        table=part_table(model)
        rows=db.execute(f"""select a.pid,a.frag,a.eid,a.topic from {table} a
            join posts p on p.id=a.pid
            join bge_parts b using(pid,seq)
            join parts x using(pid,seq)
            join refined_parts y using(pid,seq)
            where p.game=? and x.frag=y.frag and x.frag=b.frag
            and vector_dims(b.vec)=1024 and abs(vector_norm(b.vec)-1)<=0.001""",(game,)).fetchall()
        if not rows:
            continue
        groups=defaultdict(dict)
        topics={}
        for pid,text,eid,k in rows:
            if eid:
                groups[eid].setdefault(pid,text)
                topics[eid]=k
        pooled=[topics[eid] or label(g.values()) for eid,g in groups.items() if len(g)>=3]
        report[model]=dict(segments=len(rows),posts=len({r[0] for r in rows}),
            groups=len(groups),unassigned=sum(not r[2] for r in rows),
            multi_post=sum(len(g)>=2 for g in groups.values()),
            three_or_more=len(pooled),generic=pooled.count("泛评价"),
            specific=sum(k not in ("泛评价","待人工复核") for k in pooled),
            pending=pooled.count("待人工复核"))
    return report


if __name__=="__main__":
    with closing(PG(local_uri())) as db:
        for game in ("1203220","2767030"):
            print(game,audit(db,game) or "No common vectors")
