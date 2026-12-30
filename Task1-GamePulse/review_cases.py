"""Generate anonymized, offline editorial review from verified recorded API runs."""
from live_expanded import CASES, EXPECTED, ROOT, signature, read
from cross_platform import GAMES,period
from workflow import check
from graph import check_aspect
from pathlib import Path
import json

HERE=Path(__file__).resolve().parent
NOTES={
 44:("批评英雄平衡及设计方向，并与同类游戏比较。","把英雄平衡列为缺点。","两边都批评平衡，但没有足够证据定位到同一位英雄。","《漫威争锋》哪些英雄或对局场景让你感到失衡？","分别收集玩家认为偏强和偏弱的角色、模式和具体对局场景，暂不推断胜率和原因。"),
 75:("认可美术和动画，但认为社区攻击性很强。","整体印象良好，认为有攻击性的玩家不多。","两条评论评价方向相反，不足以证明社区变差或改善。","《漫威争锋》玩家为什么对社区氛围印象不同？","征集不同模式、语音及文字互动中的正反体验，明确体验因人而异。"),
 341:("认为优化很差，同时肯定游戏特色。","批评游戏优化。","两条都批评优化。关于游戏特色的肯定不构成对性能的好评。","《永劫无间》玩家说优化差，具体发生在哪些场景？","分别呈现两条优化批评。单独说明其中一位玩家也认可游戏特色，向玩家征集设备配置和复现情境。")
}

def audit():
    pairs=read(ROOT/'Expanded_pairs.json')
    rows=[]
    for idx,topic in CASES:
        r=next(x for x in pairs if x['index']==idx and x['match']['topic']==topic)
        m=r['match']
        if signature(r)!=EXPECTED[idx]:raise ValueError('Changed input')
        a=read(ROOT/'DeepSeek'/(EXPECTED[idx]+'.json'))
        d=a['result']
        ev={'P1':'Backloggd · '+r['kind']+' · '+r['text'][:500],'P2':'Steam · 原文片段 · '+m['text'][:500]}
        check(d,{k:dict(text=v) for k,v in ev.items()})
        if a['mode']!='DeepSeek' or {c['id'] for c in d['claims']}!=set(ev):raise ValueError('Missing source')
        flag=''
        try:check_aspect(d,ev)
        except ValueError as e:flag=str(e)
        b,s,n,title,angle=NOTES[idx]
        check_aspect(dict(title=title,angle=angle),ev)
        rows.append(dict(id=idx,game=GAMES[r['game']],topic=topic,period=period(r['date']),
             date=r['date'],steamDate=m['date'],score=m['score'],backloggd=b,steam=s,note=n,
             title=d['title'],angle=d['angle'],risk=d['risk'],audience=d['audience'],
             suggestion=title,revision=angle,warning=flag,calls=len(a['usage']),
             tokens=sum(u['total_tokens'] for u in a['usage'])))
    return rows

if __name__=='__main__':
    rows=audit()
    page=(HERE/'review_cases_template.html').read_text('utf-8-sig')
    (HERE/'GamePulse_Cases.html').write_text(page.replace('__CASES__',json.dumps(rows,ensure_ascii=False).replace('<',r'\u003c')),'utf8')
    print([(r['id'],r['tokens'],bool(r['warning'])) for r in rows])
