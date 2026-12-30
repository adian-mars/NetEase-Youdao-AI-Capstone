"""Offline personal review. Use a single reviewer per row. Never overwrite existing labels."""
from contextlib import closing
from collections import defaultdict
from pathlib import Path
import argparse,json,re
from engine import PG,pack,digest
from start_db import local_uri
from prepare_review import CAMPAIGN
from review_app import Label,save,MOODS,STATES,score
from desk import GAMES

ROOT=Path(__file__).parent
def rows(db,split):
    data=db.execute("""select r.rank_no,r.rev,p.game,p.body,p.lang from review_set r
        join posts p on r.pid=p.id and r.rev=p.rev where r.campaign=? and r.split=? order by rank_no""",
        (CAMPAIGN,split)).fetchall()
    if len(data)!={"dev":240,"holdout":160}[split]:
        raise ValueError("冻结样本缺失或发生修订，请先检查版本")
    return data

def sample(data):
    pools=defaultdict(list)
    for r in data:
        pools[(r[2],r[4]=='english')].append(r)
    ordered=[]
    while any(pools.values()):
        for k in sorted(pools):
            if pools[k]:
                ordered.append(pools[k].pop(0))
    return ordered

def bundle(data,split):
    items=[]
    for n,rev,g,text,lang in data:
        text=re.sub(r'https?://\S+|[\w.+-]+@[\w.-]+|@\S+|\d{8,}','〔已隐藏〕',text)
        items.append(dict(n=n,rev=rev,game=GAMES[g],text=text))
    return dict(campaign=CAMPAIGN,split=split,items=items,states=STATES,moods=MOODS,
                stamp=digest(pack([(i['n'],i['rev']) for i in items])))

def build(db):
    tpl=(ROOT/'annotate.html').read_text('utf8')
    for split in ('dev','holdout'):
        data=sample(rows(db,split))
        for label,subset in [(split,data)]+([('pilot',data[:30])] if split=='dev' else []):
            payload=bundle(subset,split)
            (ROOT/f'Label_{label}.html').write_text(tpl.replace('__PAYLOAD__',pack(payload).replace('<','\\u003c')),'utf8')
            print(label,len(subset))

def receive(db,obj,commit=False):
    split=obj['split']
    if obj.get('campaign')!=CAMPAIGN or split not in ('dev','holdout'):
        raise ValueError("批次错误")
    data=sample(rows(db,split))
    if split=='dev' and obj['stamp']==bundle(data[:30],split)['stamp']:
        data=data[:30]
    if obj['stamp']!=bundle(data,split)['stamp']:
        raise ValueError("版本不符")
    allowed={n:rev for n,rev,*_ in data}
    seen=set()
    writes=[]
    for entry in obj['answers']:
        n=entry['n']
        if type(n)!=int or n in seen or n not in allowed or entry['rev']!=allowed[n]:
            raise ValueError("重复编号或样本不符")
        seen.add(n)
        x=Label(**{k:entry[k] for k in ('rev','state','event','mood','need')})
        if x.state not in STATES or x.mood not in MOODS or (x.state=='单一话题')!=bool(x.event.strip()):
            raise ValueError(f"第 {n} 条标签不完整")
        prev=db.execute("""select h.state,h.mood,h.event,h.need,h.rev from review_set r join human_review h
             on h.campaign=r.campaign and h.pid=r.pid where r.campaign=? and r.rank_no=?""",(CAMPAIGN,n)).fetchone()
        if prev and tuple(prev)!=(x.state,x.mood,x.event.strip(),x.need.strip(),x.rev):
            raise ValueError(f"第 {n} 条已有不同结果，未覆盖。请保留原始标注。")
        if not prev:
            writes.append((n,x))
    if not seen:
        raise ValueError('没有可导入的记录')
    if commit:
        with db.conn.transaction():
            for n,x in writes:
                save(db,n,x,commit=False)
        db.commit()
    return len(seen),len(writes)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',nargs='?',type=Path)
    parser.add_argument('--commit',action='store_true')
    args=parser.parse_args()
    with closing(PG(local_uri())) as db:
        if not args.file:
            return build(db)
        obj=json.loads(args.file.read_text('utf-8-sig'))
        print('已核验、新增',receive(db,obj,args.commit),'已写入' if args.commit else '预览未写入')
        if args.commit:
            from offline_desk import build as refresh
            refresh()

if __name__=='__main__':
    main()
