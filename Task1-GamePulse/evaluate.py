"""Evaluate only current, manually labelled single-topic posts."""
import sys
from itertools import combinations
from engine import connect,mood,topic,part_table

db=connect(sys.argv[1] if len(sys.argv)>1 else "live.db")
table=part_table(sys.argv[2] if len(sys.argv)>2 else "local")
rows=db.execute(f"""select p.id,p.game,p.body,l.event,l.mood,x.eid from posts p
join labels l on l.pid=p.id and l.rev=p.rev left join {table} x on x.pid=p.id
where l.event<>'' order by p.id,x.seq""").fetchall()
unique={}
for row in rows:
    unique.setdefault(row[0],row)
if len(unique)<2:
    raise SystemExit("缺少有效人工标注，暂不报告分数")
for name,pred in [("关键词",lambda r:topic(r[2])),("归并",lambda r:r[5])]:
    tp=fp=fn=0
    for a,b in combinations(unique.values(),2):
        if a[1]!=b[1]:
            continue
        truth=a[3]==b[3]
        same=bool(pred(a)) and pred(a)==pred(b)
        tp+=same and truth
        fp+=same and not truth
        fn+=not same and truth
    denom=2*tp+fp+fn
    print(name,len(unique),tp,fp,fn,"pairwise F1",2*tp/denom if denom else "N/A")
scores=[]
for label in sorted({r[4] for r in unique.values()}):
    tp=sum(r[4]==label==mood(r[2]) for r in unique.values())
    scores.append(2*tp/sum(int(r[4]==label)+int(mood(r[2])==label) for r in unique.values()))
print("规则情绪 Macro-F1 (真实出现类别)",sum(scores)/len(scores))
