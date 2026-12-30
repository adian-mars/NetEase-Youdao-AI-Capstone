from pathlib import Path
from collections import Counter
import json,html,re
from datetime import datetime,timezone
from jet_sample import ROOT
from sky_import import parse
from desk import GAMES,identify
from discovery import expanded
def collect():
    by={}
    logs=[]
    for f in sorted(ROOT.glob('jet-*/status.json')):
        logs.append(json.loads(f.read_text('utf8')))
        for gid in GAMES:
            path=f.parent/(gid+'.json')
            if not path.exists():continue
            for uri,t,_,lang,body,url in parse(json.loads(path.read_text('utf8')),gid)[0]:
                by[gid,uri]=dict(game=GAMES[gid],t=t,lang=lang,body=body,url=url,topic=expanded(body,identify))
    return logs,sorted(by.values(),key=lambda x:-x['t'])
def utc(t):
    return datetime.fromtimestamp(t,timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
def build():
    ROOT.mkdir(parents=True,exist_ok=True)
    logs,items=collect()
    page="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';base-uri 'none'"><title>GamePulse · 第二来源核查</title><style>body{max-width:850px;margin:auto;background:#f0f5f6;color:#143950;font:16px/1.7 system-ui;padding:18px}article,header{background:white;padding:18px;margin-bottom:14px;border-radius:12px;overflow-wrap:anywhere}header{background:#15394b;color:white}a,b{color:#08786c}small{color:#536e84}</style><header>GamePulse　/　Bluesky · Jetstream<h2>第二来源候选核查</h2>仅供本地复核。已做初步推广过滤及同帖去重。命中游戏名不代表真实游玩反馈，不并入历史周报。</header>"""
    counts=Counter(x['game'] for x in items)
    page+='<article>'+ '　'.join(f'<b>{name}　{counts[name]} 条</b>' for name in GAMES.values())+'<p>采样记录 · UTC · 首末事件时间，区间可能重叠或缺失</p>'
    for l in logs:
        if l['first']:
            page+=f"<p>{utc(l['first']/1e6)} 至 {utc(l['last']/1e6)}<br>{l['events']:,} 个流事件，运行 {l['duration']} 秒</p>"
        if l.get('failure'):page+='<p>连接异常 '+html.escape(l['failure'])+'</p>'
    page+='</article>'
    page+="""<article><b>Backloggd · 历史话题对照</b><p><a href="https://backloggd.com/games/naraka-bladepoint/reviews/" rel="noreferrer" target="_blank">永劫无间</a> · 线索为上手难度与战斗机制。<br><a href="https://backloggd.com/games/marvel-rivals/reviews/" rel="noreferrer" target="_blank">漫威争锋</a> · 线索为角色平衡与组队分工。</p>评论列表需在站点界面核对。搜索摘要无法替代原帖时间和链接，不计作采集记录。</article>"""
    for x in items:
        text=re.sub(r'https?://\S+|@\S+|[\w.+-]+@[\w.-]+|\d{8,}','〔隐藏〕',x['body'])
        category=x['topic'] or '主题待判断'
        if re.search(r'illustration|fanart|fan art',text,re.I):category='同人创作 · 不计入体验反馈'
        if re.search(r'kit de accesorios|accessory kit',text,re.I):category='周边配件 · 不计入体验反馈'
        page+=f"""<article><b>{x['game']} · {category}</b><br><small>{utc(x['t'])} UTC</small><p>{html.escape(text)}</p><a target="_blank" rel="noreferrer" href="{html.escape(x['url'])}">查看原帖 ↗</a></article>"""
    (ROOT/'Jetstream_Review.html').write_text(page+'</html>','utf8')
    print('runs',len(logs),'unique',counts)
if __name__=='__main__':build()
