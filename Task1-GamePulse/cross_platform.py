"""Private, read-only cross-platform pilot. No automatic publication or API use."""
import argparse
import html
import json
import os
import re
from datetime import date, datetime, timezone
from pathlib import Path

from backloggd_review import OUT
from gpu_bridge import encode
from evidence_rules import long_key
from graph import run, CRITIC_PROMPT
from offline_replay import redact
from start_db import local_uri

GAMES = {"1203220":"永劫无间","2767030":"漫威争锋"}
RULES = {
    "学习门槛": (r"新手|上手|入坑难|入门.{0,10}(?:高|难|投入)|学习曲线|skill floor|learning curve|beginners?|new players?", "刚开始玩时，哪一步最难学？"),
    "好友互动": (r"朋友|开黑|好友|\b(?:friends?|amig[oa]s?|amis?|amies?)\b|подругой", "与朋友一起玩、认识新朋友或聊天，哪种体验最吸引你？"),
}
START, END = [int(datetime(2026,12,d,8,tzinfo=timezone.utc).timestamp()) for d in (10,17)]
LINK = re.compile(r"https://backloggd\.com/u/[\w.-]+/review/([0-9]+)/?")


def read(path):
    return json.loads(path.read_text("utf-8-sig"))


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf8")


def samples(paths):
    seen = {}
    for path in paths:
        for r in read(path):
            m = LINK.fullmatch(r["url"])
            if not m or r["game"] not in GAMES or not r["text"].strip():
                raise ValueError("Invalid review in "+path.name)
            day = date.fromisoformat(r["date"]).isoformat()
            body=r["text"].strip()
            builtin=path in (OUT/"backloggd_seed.json",OUT/"additional.json")
            item = dict(game=r["game"],date=day,url=r["url"].rstrip("/")+"/",
                        text=redact(body),kind=r.get("kind","中文概述") if builtin else "列表摘录")
            old = seen.get(m[1])
            if old and old["game"] != item["game"]:
                raise ValueError("Conflicting game for review "+m[1])
            seen.setdefault(m[1],item)
    return list(seen.values())


def period(day):
    if day in ("2026-12-10","2026-12-17"):
        return "边界日待核"
    return "周内" if "2026-12-10"<day<"2026-12-17" else "跨期"


def topics(text,rules=RULES):
    return {k for k,(pattern,_) in rules.items() if re.search(pattern,text,re.I)}


def search(db, item, vector, rules=RULES):
    rows = db.execute("""select 1-(b.vec <=> %s::vector) score,b.frag,p.url,p.t,p.body
        from bge_parts b join posts p on b.pid=p.id
        where p.src='steam' and p.game=%s and p.t>=%s and p.t<%s and b.model='bge'
        order by score desc,p.id,b.seq limit 10""",
        (json.dumps(vector),item["game"],START,END)).fetchall()
    if not rows:
        raise RuntimeError("Steam replay missing")
    reference=long_key(item['game'],item.get('full_text',item['text']))
    for rank,(score,frag,url,t,body) in enumerate(rows,1):
        if reference and long_key(item['game'],redact(body))==reference:
            continue
        common = sorted(topics(item["text"][:500],rules) & topics(redact(frag)[:500],rules))
        if common and score>=.60 and url.startswith("https://steamcommunity.com/"):
            return dict(topic=common[0],score=round(score,4),rank=rank,
                        text=redact(frag),url=url,date=datetime.fromtimestamp(t,timezone.utc).date().isoformat())
    return None


def draft(r, live=False, rules=RULES, ledger=None):
    s=r["match"]
    topic=s["topic"]
    ev={"P1":{"text":"Backloggd · "+r["kind"]+" · "+r["text"][:500]},
        "P2":{"text":"Steam · 原文片段 · "+s["text"][:500]}}
    if any(topic not in topics(x["text"][:500],rules) for x in (r,s)):
        raise ValueError("Topic absent from excerpt")
    risk=period(r["date"])+"样本，仅供选题参考，无法推断普遍性、因果关系或热度变化。"
    question=rules[topic][1]
    stages=[]
    calls=[] if ledger is None else ledger
    def model(prompt,data):
        if live:
            from workflow import llm, provider
            if provider()[0]!="deepseek" or len(calls)>=5:
                raise RuntimeError("DeepSeek only, max five calls per pair")
            calls.append({})
            return llm(GAMES[r["game"]]+"，主题为"+topic+"。"+risk+
                       "保留概述与原文的区别。选题需分别引用两个平台。"+prompt,data,
                       usage_callback=lambda u:calls[-1].update(total_tokens=u.get("total_tokens")))
        if prompt==CRITIC_PROMPT:
            claims=data["draft"]["claims"]
            ok={c["id"] for c in claims}==set(ev) and all(
                topic in topics(data["evidence"][c["id"]],rules) and c["text"]=="这段反馈提及"+topic
                for c in claims)
            return {"pass":ok,"reason":"仅检查话题与引用"}
        if "evidence" in data:
            return dict(title=GAMES[r["game"]]+" · "+topic,angle=question,
                        risk=risk,audience="相关玩家",claims=[dict(id=k,text="这段反馈提及"+topic) for k in ev])
        return dict(needs="具体诉求待核实",counter="未系统抽取反例",moods="未判定",unknown=risk)
    result=run(ev,model,trace=lambda name,status:stages.append((name,status)))
    if {c["id"] for c in result["claims"]}!=set(ev):
        raise ValueError("Missing source")
    return dict(result=result,stages=stages,mode="DeepSeek" if live else "离线规则",usage=calls)


def report(rows):
    esc=html.escape
    total=sum(bool(r["match"]) for r in rows)
    inside=sum(bool(r["match"]) and period(r["date"])=="周内" for r in rows)
    page=['''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
    <title>GamePulse · 跨平台选题</title><style>body{max-width:920px;margin:auto;padding:20px;background:#edf3f5;color:#183749;font:16px/1.7 system-ui}header,article{background:white;padding:20px;border-radius:16px;margin:14px 0;overflow-wrap:anywhere}header{background:#14374a;color:white}h2{font-size:20px;margin:0}small{color:#546679}a,b{color:#00766b}aside{background:#edf8f6;padding:14px;border-radius:10px}</style>
    <header>GAMEPULSE　 /　跨平台选题试验<h1>两款游戏，两个观察话题</h1>''',
    f'Backloggd {len(rows)} 条　·　候选配对 {total} 条　·　其中周内 {inside} 条</header>',
    '<p>以 Backloggd 页面日期对照 Steam 历史周（2026 年 12 月 10 日至 17 日，均为 UTC 08:00）。边界日单列。BGE-M3 在同款游戏中检索前十个片段，取余弦相似度至少 0.60 且双方都提到学习门槛或好友互动的首个结果。阈值为探索性设置，分数不表示正确率。</p>',
    '<p>人工选样且概述可能改变语义。配对只表明话题相近，不代表立场相同或同一事件。离线规则只核对关键词和引用。未配对样本保留在下方。结果独立于盲评及主榜。</p>']
    def line(label,x):
        return f'<p><a href="{esc(x["url"])}" rel="noreferrer" target="_blank">{esc(label)} ↗</a>　{esc(x["date"])}<br>{esc(x["text"])}</p>'
    for r in sorted(rows,key=lambda x:not x["match"]):
        s=r["match"]
        page.append('<article><h2>'+GAMES[r["game"]]+'　·　'+period(r["date"])+'　·　'+(s["topic"] if s else "未配对")+'</h2>'+line("Backloggd "+r["kind"],r))
        if s:
            a=r["agent"]
            d=a["result"]
            page.append(f'<small>余弦相似度 {s["score"]}　·　检索排名 {s["rank"]}</small>'+line("Steam 原文片段",s)+
                        '<aside><b>'+a["mode"]+' · '+esc(d["title"])+'</b><br>'+esc(d["angle"])+'<br><small>'+esc(d["risk"])+'</small></aside>')
        page.append('</article>')
    return ''.join(page)+'</html>'


def main():
    import psycopg
    p=argparse.ArgumentParser()
    p.add_argument("files",nargs="*",type=Path)
    p.add_argument("--deepseek",action="store_true",help="Only built-in sample pairs, up to 3 pairs")
    args=p.parse_args()
    if args.deepseek and args.files:
        p.error("Imported material is offline only")
    os.environ.update(OTEL_SDK_DISABLED="true",LANGCHAIN_TRACING_V2="false",LANGSMITH_TRACING="false")
    paths=args.files+[f for f in (OUT/"backloggd_seed.json",OUT/"additional.json") if f.exists()]
    rows=samples(paths)
    if not rows:
        p.error("Provide Backloggd_samples.json")
    cache=OUT/"cpu_vectors.json"
    vectors=read(cache) if cache.exists() else {}
    missing=list(dict.fromkeys(r["text"] for r in rows if r["text"] not in vectors))
    if missing:
        vectors.update(zip(missing,encode(missing,cpu=True),strict=True))
        dump(cache,vectors)
    with psycopg.connect(local_uri(),options="-c default_transaction_read_only=on") as db:
        for r in rows:
            r["match"]=search(db,r,vectors[r["text"]])
    if args.deepseek and sum(bool(r["match"]) for r in rows)>3:
        p.error("Exceeded paid batch size")
    for r in rows:
        if r["match"]:
            r["agent"]=draft(r,args.deepseek)
            print(r["game"],r["date"],r["match"]["topic"],r["match"]["score"],r["match"]["text"][:100])
    name="CrossPlatform"+("_DeepSeek" if args.deepseek else "")
    dump(OUT/(name+".json"),rows)
    (OUT/(name+".html")).write_text(report(rows),"utf8")
    print(name,len(rows),"reviews")


if __name__=="__main__":
    main()

