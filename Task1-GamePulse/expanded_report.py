from expanded_batch import ROOT,read,ALL,NEW,period,GAMES,escape,Counter
from pathlib import Path
def render():
    pairs=read(ROOT/'Expanded_pairs.json')
    log=read(ROOT/'Expanded_eval.json')
    total=len(pairs)
    week=sum(period(r['date'])=='周内' for r in pairs)
    boundary=sum(period(r['date'])=='边界日待核' for r in pairs)
    other=total-week-boundary
    done=sum(r['encoded'] for r in log)
    fresh=sum(bool(r['match']) for r in log)
    lex=sum(bool(r['lexical']) for r in log)
    overlap=sum(bool(r['lexical'] and r['match'] and r['lexical']['url']==r['match']['url']) for r in log)
    nback=len({r['url'] for r in pairs})
    nsteam=len({r['match']['url'] for r in pairs})
    table=[]
    for k in ALL:
        a=[r for r in log if r['topic']==k]
        b=[r for r in pairs if r['match']['topic']==k]
        table.append([k,len(a) if a else '—',sum(x['encoded'] for x in a) if a else '—',len(b),sum(period(x['date'])=='周内' for x in b)])
    intro=f'418 条原帖中排除 2 条剧透占位，保留 416 条。共找到 {total} 组候选，涉及 {nback} 条 Backloggd 原帖、{nsteam} 条 Steam 原帖。按页面日期划分，周内 {week} 组，边界日 {boundary} 组，跨期 {other} 组。'
    method=f'新增五个话题覆盖 {len(set(x["index"] for x in log))} 条评论、{len(log)} 个评论与话题组合。全部组合按同游戏、同话题预筛再用 BM25 排序，{lex} 个有正分。BGE-M3 已处理 {done} 个组合，另有 {len(log)-done} 个未编码。已处理部分优先覆盖短文本。两种方法选中同一 Steam 原帖的组合有 {overlap} 个。候选集合与判定条件不同，不能用命中数量判断优劣。'
    explain='BGE-M3 在同游戏的 Steam 历史周中检索前十个片段，取余弦相似度至少 0.60 且双方话题词一致的首个结果。原两话题按每帖最多一组保留，共 14 组；新增话题按每帖每话题最多一组，新增 '+str(fresh)+' 组。表中横线表示沿用旧实验口径。没有独立相关性标注，不能报告匹配准确率。'
    example='《漫威争锋》12 月 15 日的评论与 Steam 样本都批评英雄平衡，但没有指向同一名英雄。另一组跨期评论对社区氛围的评价相反。运营可追问发生场景，不能直接写成全社区共识。'
    note='历史周为 2026 年 12 月 10 日 08:00 至 17 日 08:00 UTC。Backloggd 只取页面日期，首尾两天单列。原始样本中《永劫无间》140 条均在周外，《漫威争锋》278 条中 23 条在周内、8 条在边界日。仅作独立补充，未并入原有热度、盲评或消融实验。'
    head=['话题','新增初筛','已编码','候选组','周内组']
    page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'"><title>GamePulse · 跨平台复核</title><style>body{background:#eff4f6;color:#13354a;margin:24px auto;max-width:920px;font:16px/1.75 system-ui;padding:12px}section,header,article{background:white;padding:22px;border-radius:14px;margin:12px 0;overflow-wrap:anywhere}header{background:#12384b;color:white}h1,h2{margin:0}table{width:100%;text-align:right;border-collapse:collapse}td,th{padding:6px;border-bottom:1px solid #dce7ed}td:first-child,th:first-child{text-align:left}summary,a,b{color:#006e62;cursor:pointer}summary{padding:12px;font-weight:bold}small{color:#506376}</style>'''
    page+=f'<header>GAMEPULSE　/　2026.12.27<h1>跨平台话题复核</h1>{intro}</header><section><table>'
    for row in [head]+table:
        page+='<tr>'+''.join(f'<td>{v}</td>' for v in row)+'</tr>'
    page+='</table><p>'+example+'</p><details><summary>数据与方法</summary>'+''.join('<p>'+x+'</p>' for x in (note,method,explain))+'</details></section>'
    public=page+'</html>'
    page+='<p>内部核对页 · 选题由离线规则生成。原帖链接可能含用户名，请勿公开分发。</p>'
    for label in ['周内','边界日待核','跨期']:
        selected=[r for r in pairs if period(r['date'])==label]
        page+='<details '+('open' if label=='周内' else '')+f'><summary>{label} · {len(selected)} 组</summary>'
        for x in sorted(selected,key=lambda r:(r['match']['topic'],-r['match']['score'])):
            m=x['match']
            page+=f'<article><b>{GAMES[x["game"]]} · {m["topic"]}</b>　余弦 {m["score"]} · 排名 {m["rank"]}'
            for source,z in [('Backloggd',x),('Steam',m)]:
                page+=f'<p><a href="{escape(z["url"])}" target="_blank" rel="noreferrer">{source} · {z["date"]} ↗</a><br>{escape(z["text"][:500])}</p>'
            page+='<small>可追问　'+escape(x['agent']['result']['angle'])+'</small></article>'
        page+='</details>'
    (ROOT/'Expanded_Review.html').write_text(page+'</html>','utf8')
    Path('GamePulse_Cross.html').write_text(public,'utf8')
    report=Path('GamePulse_Report.md')
    title='## Backloggd 跨平台补充实验'
    tail=report.read_text('utf-8-sig').partition('## 端到端案例与人机分工')
    md=report.read_text('utf-8-sig').split(title)[0].rstrip().replace('12 月 26 日。当前版本','12 月 27 日。当前版本').replace('第二平台新增、','第二平台持续更新、')
    md+='\n\n'+title+'\n\n'+intro+'\n\n'+note+'\n\n'
    for row in [head,['---']*5]+table:
        md+='| '+' | '.join(map(str,row))+' |\n'
    report.write_text(md+'\n'+'\n\n'.join([method,explain,example,'候选配对使用离线规则。另选三组进行 DeepSeek 实测，平衡性、社区氛围和性能优化分别报告 1,443、1,603、1,354 tokens，共 9 次调用、4,400 tokens。三组均通过流程校验，六处引用与输入一致。仅平衡性属于同期。性能优化案例中，两条评论都批评优化，正面评价针对游戏特色，生成角度仍须编辑复核。三组为定向案例，不能估计总体准确率。'])+'\n\n'+tail[1]+tail[2],'utf8')
if __name__=='__main__':render()
