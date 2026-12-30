"""Export aggregate results only, no JS, users, credentials, URLs or raw comments."""
from contextlib import closing
from pathlib import Path
from html import escape
from engine import connect,topic
from prepare_review import cases,CAMPAIGN
from casebook import casebook

def render(db):
    rows=cases(db)
    stats=[]
    for model in ("local","refined"):
        comparisons=[(topic(text,model),target) for _,text,target in rows]
        stats.append((sum(a==b for a,b in comparisons),sum(bool(a) and not b for a,b in comparisons)))
    groups=db.execute("""select split,count(*),count(h.pid) from review_set r
      join posts p on p.id=r.pid and p.rev=r.rev left join human_review h
      on h.pid=r.pid and h.rev=r.rev and h.campaign=r.campaign
      where r.campaign=? group by split order by split""",(CAMPAIGN,)).fetchall()
    cards=casebook(db)
    out="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>GamePulse · 数据复核快照</title><style>
body{background:#f1f5f6;font:16px/1.7 system-ui;color:#123445;margin:0}main{width:min(920px,90%);margin:40px auto}strong{color:#007564}
article{padding:20px 25px;background:white;border-radius:14px;margin:15px 0}h2{font-size:20px;margin:0}
small{color:#546577}aside{color:#81530b}table{width:100%;text-align:left;border-collapse:collapse}td,th{padding:9px 0;border-bottom:1px solid #dde6eb}
</style><main><strong>GAMEPULSE　/　任务一 A　·　离线快照</strong><h1>已采集玩家反馈复核</h1>
<aside>本页只显示汇总，不连接网络。未完成跨平台验证，不用于批准营销选题。</aside>
<article><h2>原始记录</h2><table><tr><th>游戏</th><th>Steam</th><th>Bluesky</th></tr>"""
    for game,name in [("2767030","漫威争锋"),("1203220","永劫无间")]:
        counts=dict(db.execute("select src,count(*) from posts where game=? group by src",(game,)).fetchall())
        out+=f"<tr><td>{name}</td><td>{counts.get('steam',0)}</td><td>{counts.get('sky','采集失败')}</td></tr>"
    out+="</table><small>原始命中包含推广与低信息记录。</small></article>"
    for c in cards:
        out+=f"""<article><h2>{escape(c['title'])} · {len(c['items'])} 条</h2><small>{c['start']} 至 {c['end']} · {c['phase']}</small>
        <p>{escape(c['action'])}</p><aside>{escape(c['limit'])}</aside></article>"""
    out+=f"""<article><h2>开发样本检查 · {len(rows)} 个片段</h2>
    <p>与 AI 复核分类一致的片段从 {stats[0][0]} 条增至 {stats[1][0]} 条。无关误命中从 {stats[0][1]} 条降至 {stats[1][1]} 条。</p>
    <small>选自旧规则命中样本，已用于调整规则。不能推断总体准确率或召回率。</small></article><article><h2>独立人工复核进度</h2>"""
    for split,n,done in groups:
        out+=f"<p>{'开发组' if split=='dev' else '留出组'}　{done} / {n}</p>"
    return out+"</article></main></html>"

if __name__=="__main__":
    with closing(connect("postgres")) as db:
        Path(__file__).with_name("GamePulse_Audit.html").write_text(render(db),encoding="utf8")
