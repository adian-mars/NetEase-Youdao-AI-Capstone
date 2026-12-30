"""Controlled pilot. Default is preview. No user IDs, no automatic submission."""
import argparse,os,json,secrets,random
from urllib.error import HTTPError,URLError
from deepseek_key import read_key
from pathlib import Path
from contextlib import closing
from desk import PG,local_uri
from real_trial import CASES,pilot
from graph import run
from workflow import llm,check
from engine import pack,digest
from experiments import agents

ROOT=Path(__file__).parent
FOLDER=ROOT/'exports'/'comparison'
VERSION="paired-v1"
def compare(game,ev,model):
    usage=[]
    initial=[]
    context=f"《{game}》玩家样本仅来自 Steam 过往评论。用中文回答。不能推断热度或趋势，不补造具体事件。"
    def call(prompt,data):
        if len(usage)>=6:
            raise ValueError("Call limit reached")
        token={}
        usage.append(token)
        result=model(context+prompt,data,usage_callback=lambda u:token.update(u))
        if type(token.get('total_tokens'))!=int:
            raise ValueError("Missing token usage")
        return result
    def chain(prompt,data):
        if 'draft' in data and not initial:
            initial.append((json.loads(pack(data["draft"])),len(usage)))
        return call(prompt,data)
    full=run(ev,chain)
    n=len(usage)
    first,index=initial[0]
    base=call('直接生成运营选题，返回 JSON 对象，title、angle、audience、risk 为中文字符串。claims 为一至三项数组，每项包含 id（证据原键）、text（由证据直接支持的事实）。不要写数字、链接或编号到正文。',{k:v['text'] for k,v in ev.items()})
    for c in base['claims']:
        k=c['id']
        c.update(kind='player',quote=ev[k]['text'])
    def arm(d,us):
        check(d,ev)
        return dict(text={k:d[k] for k in ('title','angle','risk','audience')},
                    tokens=sum(t['total_tokens'] for t in us))
    return dict(single=arm(base,usage[n:]),without_critic=arm(first,usage[:index]),full=arm(full,usage[:n]))

def blind(records,*,merge=False):
    cards=[]
    mapping={}
    for r in records:
        seen={}
        for name,arm in r['arms'].items():
            signature=pack(arm['text'])
            entry=[r['id'],name,arm['tokens']]
            if merge and signature in seen:
                mapping[seen[signature]].append(entry)
                continue
            code=secrets.token_hex(8)
            seen[signature]=code
            mapping[code]=[entry] if merge else entry
            cards.append(dict(code=code,game=r['game'],evidence=[x['text'] for x in r['ev'].values()],**arm['text']))
    random.SystemRandom().shuffle(cards)
    return cards,mapping

def grade(mapping,answers):
    if set(mapping)!=set(answers) or not mapping:
        raise ValueError("答卷不完整或版本不对应")
    cases={}
    for code,entries in mapping.items():
        row=answers[code]
        for key,arm,tokens in (entries if isinstance(entries[0],list) else [entries]):
            arms=cases.setdefault(key,dict(id=key,arms={},reviewed=True))['arms']
            if arm in arms:
                raise ValueError("Duplicate trial arm")
            arms[arm]=dict(supported=row['supported'],accepted=row['accepted'],tokens=tokens)
    return agents(list(cases.values()))

def replay():
    """Reconstruct only pre/post-Critic text equality for validated first-pass runs."""
    from real_trial import review_cached
    rows=[]
    with closing(PG(local_uri())) as db:
        for case,only in [('optimization',False),('optimization',True),('balance',True),('community',True)]:
            ev,refs=pilot(db,case=case,players_only=only)
            file=ROOT/'exports'/('trial-'+digest(pack([ev,refs]))+'.json')
            record=json.loads(file.read_text('utf8'))
            review_cached(record,ev,refs)
            usage=record['usage']
            if len(usage)!=3 or record['draft']['attempts']!=1:
                raise ValueError("Cannot infer the initial draft for a retried workflow")
            a,b,c=[u['total_tokens'] for u in usage]
            rows.append(dict(case=case,players_only=only,source=file.name,
                             before=a+b,critic=c,full=a+b+c,rewrites=0))
    report=dict(cases=rows,totals={k:sum(r[k] for r in rows) for k in ('before','critic','full','rewrites')},
                note="Inferred from first-pass accepted runs. No independent baseline or blind ratings.")
    FOLDER.mkdir(exist_ok=True,parents=True)
    (FOLDER/'historical_cost.json').write_text(json.dumps(report,indent=2),'utf8')
    print(report['totals'])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generate',action="store_true")
    parser.add_argument('--grade',type=Path)
    parser.add_argument('--replay',action='store_true')
    parser.add_argument('--open',action='store_true')
    args=parser.parse_args()
    if args.replay:
        return replay()
    if args.grade:
        data=json.loads(args.grade.read_text('utf-8-sig'))
        key=data['batch']
        if not isinstance(key,str) or len(key)!=20 or not key.isalnum():
            raise ValueError("Invalid batch")
        mapping=json.loads((FOLDER/(key+'.map.json')).read_text('utf8'))
        result=grade(mapping,data["answers"])
        dest=FOLDER/(key+'.scores.json')
        dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
        print(result,dest.name)
        return
    os.environ.update(GP_PROVIDER='deepseek',GP_MODEL='deepseek-flash',LANGSMITH_TRACING='false',LANGCHAIN_TRACING_V2='false')
    jobs=[]
    with closing(PG(local_uri())) as db:
        for case,(_,game,*_) in CASES.items():
            ev,refs=pilot(db,case=case,players_only=True)
            key=digest(pack([ev,refs,VERSION]))
            dest=FOLDER/(key+'.json')
            print(game,case,'cached' if dest.exists() else 'pending',*[x['text'] for x in ev.values()])
            jobs.append((game,ev,key,dest))
    limit=6*sum(not j[-1].exists() for j in jobs)
    print("Maximum new paid calls",limit)
    if not args.generate:
        return
    if limit:
        if not read_key():
            raise SystemExit('No saved key. Run .\\.venv\\Scripts\\python.exe deepseek_key.py setup in your Windows account.')
        if input('Confirm permitted use and paid generation [y/N] ').strip().lower()!='y':
            return
    FOLDER.mkdir(exist_ok=True,parents=True)
    records=[]
    for game,ev,key,dest in jobs:
        if not dest.exists():
            print('Generating',game,key,flush=True)
            arms=compare(game,ev,llm)
            with dest.open("x",encoding="utf8") as fp:
                fp.write(pack(dict(id=key,game=game,ev=ev,arms=arms)))
        records.append(json.loads(dest.read_text("utf8")))
    batch=digest(pack(['blind-v2',records]))
    path=FOLDER/('Blind-'+batch+'.html')
    if path.exists() and (FOLDER/(batch+'.map.json')).exists():
        print('Existing blind review:',path)
        if args.open:
            os.startfile(str(path))
        return
    cards,mapping=blind(records,merge=True)
    (FOLDER/(batch+'.map.json')).write_text(pack(mapping),'utf8')
    html=(ROOT/'blind_template.html').read_text('utf-8-sig').replace('__DATA__',pack(dict(batch=batch,cards=cards)).replace('<','\\u003c'))
    path.write_text(html,'utf8')
    print('Distinct cards:',len(cards),path)
    if args.open:
        os.startfile(str(path))

if __name__=="__main__":
    try:
        main()
    except HTTPError as e:
        raise SystemExit(f'DeepSeek HTTP {e.code}. Completed topics preserved.') from None
    except (URLError,TimeoutError):
        raise SystemExit('Network error. Completed topics preserved. Check usage before retrying.') from None
    except (ValueError,KeyError,TypeError) as e:
        raise SystemExit(f'Validation failed ({type(e).__name__}). Completed topics preserved. Check usage before retrying.') from None
