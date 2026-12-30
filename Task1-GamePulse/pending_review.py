"""Build a private review sheet for the Dec 27 snapshot. Do not add to public archives."""
from html import escape
from evidence_audit import ROOT,read
from cross_platform import period
NOTES={
 (368,"性能优化"):("证据不足","一方提到冻结、崩溃和浏览器异常，另一方仅笼统要求优化。不能合并为同一种崩溃。"),
 (3,"社区氛围"):("同话题","双方都批评社区中的攻击性行为，没有共同的具体对局或发生时间。"),
 (49,"性能优化"):("同话题","两条西语评论均希望改善优化。中低配置设备只在 Steam 一侧被提及，不能推断双方配置相同。"),
 (97,"平衡性"):("同话题","一方不满平衡表现，一方质疑平衡团队。没有相同的具体角色和改动。"),
 (97,"匹配机制"):("同话题","双方都质疑匹配体验，只有一方提到新玩家。不能据此断言存在操控。"),
 (174,"付费定价"):("同话题","双方都批评商业化方式，没有锁定同一商品或价格调整。"),
 (187,"平衡性"):("对象不同","一方肯定角色加强、削弱和重做带来的变化，另一方抱怨组队影响对局公平。不要合并。"),
 (236,"性能优化"):("证据不足","一方批评优化，另一方提到低画质崩溃。不能推断故障源相同。")
}
def build():
    dense=read(ROOT/'Expanded_eval.json')
    sparse=read(ROOT/'Sparse_control.json')
    page=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>GamePulse · 候选复核</title><style>body{max-width:940px;margin:20px auto;background:#edf4f6;color:#173549;font:16px/1.7 system-ui;padding:14px}article,header{border-radius:12px;background:white;padding:22px;margin-bottom:12px;overflow-wrap:anywhere}header{background:#103449;color:white}a,b{color:#007466}h2{font-size:19px}summary{cursor:pointer}</style>
<header>GAMEPULSE　/　仅供内部复核<h1>相似文本能支持什么结论？</h1>两种检索方法命中同一篇 Steam 原帖的 8 个未编码组合，涉及 7 条 Backloggd 评论。初审保留 5 组同话题，2 组证据不足，1 组对象不同。未确认同一事件。以下为辅助分析，不计入人工盲评。</header>''']
    keys=set()
    for r in sorted(dense,key=lambda r:period(r['date'])!='周内'):
        key=(r['index'],r['topic'])
        v=next(x for x in sparse if (x['index'],x['topic'])==key)
        if v['bge_available'] or not v['same_as_bm25']:continue
        if key not in NOTES or v['url']!=r['lexical']['url']:raise ValueError('Recheck changed snapshot')
        keys.add(key)
        status,reason=NOTES[key]
        page.append(f"<article><b>{period(r['date'])} · {status}</b><h2>#{key[0]}　{key[1]}</h2>{reason}<details><summary>查看两侧片段及原帖</summary>")
        for platform,x in [('Backloggd',r),('Steam',r['lexical'])]:
            if not x['url'].startswith(('https://backloggd.com/u/','https://steamcommunity.com/')):raise ValueError('Unexpected URL')
            page.append(f"<p><a rel='noreferrer' target='_blank' href='{escape(x['url'])}'>{platform} · {x['date']} ↗</a><br>{escape(x['text'])}</p>")
        page.append('</details></article>')
    if keys!=NOTES.keys():raise ValueError('Review set changed')
    (ROOT/'Pending_Review.html').write_text(''.join(page)+'</html>','utf8')
if __name__=='__main__':build()
