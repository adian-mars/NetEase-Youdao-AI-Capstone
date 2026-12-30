"""Repeat the three user-supplied questions. No network without explicit opt-in."""
import html
import json
import re
import zipfile
from datetime import datetime
from pathlib import Path
import online
from server import provider,Problem,read_key

ROOT=Path(__file__).resolve().parent
BASE=json.loads((ROOT/"baseline.json").read_text("utf8"))
LABELS=["停电传言","终报原因追问","奥运会主办城市"]
CHECKS=["是否区分旧闻与事故归因，且没有把摘要未提及当作反证？","是否明确列出至少两项具体因素并说明如何影响电网？","是否明确指出巴黎举办 2024 年夏奥会、洛杉矶举办 2028 年夏奥会？"]

def flags(idx,msg):
    if idx==1:
        terms=["振荡|震荡","电压|无功","脱网|断开|跳闸|切机","减载|出力|功率下降","连锁|级联"]
        return "原因相关词组命中 "+str(sum(bool(re.search(t,msg)) for t in terms))+"/5"
    if idx==2:
        return "城市与年份关键词 "+str(sum(t in msg for t in ("巴黎","洛杉矶","2024","2028")))+"/4"
    return "提到 2021 年旧闻" if "2021" in msg else "未提及 2021 年"

def escape(x):
    return html.escape(str(x),quote=True)

def report(records):
    page="""<!doctype html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>ThreadLens 版本对照</title><style>body{background:#f3f6f9;color:#16314a;font:16px/1.7 system-ui;max-width:1020px;margin:auto;padding:24px}
section{background:white;border:1px solid #d6e2ec;margin:18px auto;padding:20px;border-radius:14px;break-inside:avoid}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:20px}b,a{color:#00665c}small{color:#456079}
blockquote{border-left:3px solid teal;padding-left:14px;margin:12px 0}article{overflow-wrap:anywhere}
@media(max-width:700px){.grid{display:block}}</style><h1>ThreadLens · 三轮版本对照</h1>
<p>两组讨论，同题复测。搜索时间、网页和模型返回均可能变化。关键词只辅助定位差异，不是准确率。旧版未记录耗时。以下词元数不含搜索与读取费用。</p>"""
    for idx,r in enumerate(records):
        page+=f'<section><h2>{idx+1} · {LABELS[idx]}</h2><b>{escape(r["post"])}</b><p>{escape(r["q"])}</p><div class="grid">'
        for tag in ("v1.3","v1.4.1"):
            x=r[tag]
            page+='<article><h3>'+tag+'</h3>'
            if "error" in x:
                page+='<p>'+escape(x["error"])+'</p></article>'
                continue
            page+=f'<b>{escape(x["verdict"])}</b><p>{escape(x["msg"])}</p><small>{escape(flags(idx,x["msg"]))} · {escape(x.get("tokens") or "未知")} tokens</small>'
            if tag=="v1.4.1":
                page+=f'<p>{escape(x["review"])} · {x["ms"]/1000:.1f} 秒</p>'
                for f in x["fetches"]:
                    page+=f'<div><small>{escape(f["domain"])} · {escape(f["status"])}</small></div>'
            page+='<p>搜索词　'+escape(x['query'])+'</p>'
            sources=x.get("sources",[]) if tag=="v1.4.1" else [{"url":u} for u in x["urls"]]
            for j,d in enumerate(sources,1):
                if d["url"].startswith("https://"):
                    page+=f'<div><a rel="noreferrer" target="_blank" href="{escape(d["url"])}">[{j}] {escape(d.get("title","原始链接"))}</a> {escape(d.get("kind",""))}</div>'
                if d.get("quote"):
                    page+='<blockquote>'+escape(d["quote"])+'</blockquote>'
            page+='</article>'
        page+='</div><hr>人工复核　'+CHECKS[idx]+'</section>'
    return page+'</html>'

def run(key,fn=online.check):
    records=[]
    for case in BASE:
        history=[]
        for old in case["rows"]:
            idx=len(records)
            print("Testing",idx+1,"/ 3",flush=True)
            req=dict(post=case["post"],q=old["q"],paid=True,history=history.copy())
            if old["parent"] and not history:
                out={"error":"上一轮失败，跳过依赖它的追问。"}
            else:
                try:
                    out=fn(req,key,provider,online.search,Problem)
                    history.append(dict(q=req["q"],msg=out["msg"]))
                except (online.Invalid,Problem) as exc:
                    out={"error":str(exc)}
            records.append({"post":case["post"],"q":old["q"],"v1.3":old,"v1.4.1":out})
            print(out.get("error",out.get("review")),flush=True)
            yield records
            if "error" in out and any(s in out["error"] for s in ("401","402","403","429","连接失败","无法连接")):
                return

def save(records,path):
    temp=path.with_suffix(".part")
    with zipfile.ZipFile(temp,"w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("comparison.html",report(records).encode())
        z.writestr("results.json",json.dumps(records,ensure_ascii=False,indent=2).encode())
    temp.replace(path)

if __name__=="__main__":
    print("ThreadLens v1.4.1 · 复测 v1.3 的三轮问题")
    for case in BASE:
        print(case['post'])
        for r in case['rows']:
            print("  ",r['q'])
    print("向 DeepSeek 发送以上公开案例和对应追问上下文。上限 9 次模型、3 次搜索、6 次网页读取。均可能收费，无自动重试。")
    if input("确认运行？[y/N] ").strip().lower()!="y":
        print("已取消，未发出请求。"); raise SystemExit(0)
    key=read_key()
    if not key:
        raise SystemExit("请先运行 python local_key.py setup")
    path=ROOT/("ThreadLens_141_results_"+datetime.now().strftime("%Y%m%d_%H%M%S")+".zip")
    for records in run(key):
        save(records,path)
    print("记录已保存",path)
    print("复核通过",sum(bool(r["v1.4.1"].get("sources")) for r in records),"/ 3")
    print("请求完成轮数",sum("error" not in r["v1.4.1"] for r in records),"/ 3。请打开 comparison.html 复核结论。")

