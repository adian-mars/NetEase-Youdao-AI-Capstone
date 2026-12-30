"""Read-only evaluation. No network fetches, model calls or changes to historical databases."""
from contextlib import closing, redirect_stdout
from collections import Counter, defaultdict
from io import StringIO
import json,re,sqlite3,unicodedata
from pathlib import Path
from engine import connect
from sources import GAMES,STEAM,sync
from sync_audit import inspect
from cross_platform import START,END,period,samples,OUT,read,dump

ROOT=OUT/'dec27'
from evidence_rules import norm,long_key

def archives():
    path=Path(__file__).parent/'verified.db'
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        return db.execute("""select id,game,t,lang,body,url from posts where src='steam'
            and t>=? and t<? order by t,id""",(START,END)).fetchall()

def replay(posts):
    # Use the frozen final text, not a reconstruction of edits or source availability.
    def fetch(endpoint,params):
        if endpoint!=STEAM:return {'posts':[]}
        a=json.loads(params['input_json'])
        if 'date_range_start' not in a:return {'response':{}}
        found=[row for row in posts if row[1]==str(a['appid']) and a['date_range_start']<=row[2]<=a['date_range_end']]
        offset=0 if a['cursor']=='*' else int(a['cursor'])
        page=found[offset:offset+100]
        return {'response':{'cursor':str(offset+100) if offset+100<len(found) else '',
            'reviews':[dict(recommendationid=ids[pid],author=dict(steamid=0),timestamp_created=t,
                timestamp_updated=t,review=b,language=l) for pid,_,t,l,b,_ in page]}}
    with closing(connect(':memory:')) as db, redirect_stdout(StringIO()):
        # Keep fixture IDs stable even when query overlap changes the page offset.
        ids={pid:i for i,(pid,*_) in enumerate(posts)}
        for stop in range(START+86400,END+1,86400):
            sync(db,stop,fetch)
        stats={}
        for game in GAMES:
            batches=db.execute("""select stop,received,added,edited,unchanged,fresh from sync_counts
                where src='steam' and game=? order by stop""",(game,)).fetchall()
            expected=sum(p[1]==game for p in posts)
            actual=db.execute("select count(*) from posts where game=?",(game,)).fetchone()[0]
            if actual!=expected or len(batches)!=7 or sum(b[3] for b in batches):
                raise ValueError('Historical replay mismatch')
            stats[game]=dict(batches=batches,unique=actual,overlap=sum(b[4] for b in batches),
                fresh=sum(b[5] or 0 for b in batches))
        return stats

def classify(back,steam):
    if back['game']!=steam['game']:return '不同游戏'
    if long_key(back['game'],back['text']) and norm(back['text'])==norm(steam['text']):
        return '重复长文本'
    if period(back['date'])!='周内' or not START<=steam['t']<END:return '时间未对齐'
    entities=[r'jubilee|李千欢',r'deadpool|死侍',r'spider.man|蜘蛛侠',r'iron man|钢铁侠',
              r'black panther|黑豹',r'武田信忠|takeda nobutada']
    actions=[r'nerf\w*|削弱',r'buff(?:s|ed)?\b|加强',r'上线|release[d]?\b',r'修复|fix(?:ed)?\b']
    def mentions(pattern):
        return all(re.search(pattern,x['text'],re.I) for x in [back,steam])
    version=r'(?:season\s*|赛季\s*|版本\s*|patch\s*|v)(\d+(?:\.\d+)*)'
    versions=[set(re.findall(version,x['text'],re.I)) for x in (back,steam)]
    if any(map(mentions,entities)) and any(map(mentions,actions)) and versions[0]&versions[1]:
        return '待人工核实同事件'
    return '缺少共同对象、动作或版本'

def evaluate():
    posts=archives()
    rows=samples([ROOT/'Backloggd_samples.json'])
    lookup=defaultdict(list)
    for _,g,t,lang,body,url in posts:
        if key:=long_key(g,body):lookup[key].append(url)
    dup=[]
    for i,r in enumerate(rows,1):
        urls=lookup.get(long_key(r['game'],r['text']))
        if urls:dup.append(dict(index=i,back=r['url'],steam=urls,length=len(norm(r['text'])),date=r['date']))
    evidence=[]
    for r in read(ROOT/'Expanded_pairs.json'):
        hit=r['match']
        matches=[p for p in posts if p[5]==hit['url'] and p[1]==r['game']]
        if len(matches)!=1:raise ValueError('Missing or ambiguous original')
        _,g,t,lang,text,url=matches[0]
        back=rows[r['index']-1]
        if back['url']!=r['url']:raise ValueError('Source mismatch')
        verdict=classify(back,dict(game=g,text=text,t=t))
        evidence.append(dict(index=r['index'],topic=hit['topic'],verdict=verdict,back=back['url'],steam=url))
    results=dict(mode='historical replay only',replay=replay(posts),duplicates=dup,pairs=evidence)
    dump(ROOT/'evidence_audit.json',results)
    print({g:(x['unique'],x['overlap'],x['fresh']) for g,x in results['replay'].items()})
    print('duplicate groups',[(x['index'],x['length']) for x in dup])
    print(Counter(x['verdict'] for x in evidence))
    return results
if __name__=='__main__':evaluate()

