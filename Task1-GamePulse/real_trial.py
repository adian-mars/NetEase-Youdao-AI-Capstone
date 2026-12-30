"""Opt-in historical pilot. Never approves a topic or sends account identifiers."""
import os
import argparse
import json
from urllib.error import HTTPError, URLError
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone
from engine import PG, digest, pack
from start_db import local_uri
from workflow import llm, check
from deepseek_key import read_key
from graph import run


CASES={
    "optimization": ("1203220","永劫无间","2a73eec51770393ddc9e",
                     {"优化太差了","优化太烂","优化真差"}),
    "balance": ("2767030","漫威争锋","8cf85c4043fb16688027",
                {"Balance is awful.","balancing is horrible","The balancing is garbage."}),
    "community": ("2767030","漫威争锋","4812f343b0c5a9c8be30",
                  {"It sadly can have a toxic community.","the community is toxic","Toxic community."}),
}


def pilot(db, *, players_only=False, case="optimization"):
    game,_,eid,expected=CASES[case]
    rows=db.execute("""select distinct p.id,p.rev,b.frag from bge_parts b join posts p on p.id=b.pid
        where p.game=? and p.src='steam' and b.eid=? and b.model='bge'
        and p.t>=? and p.t<? and vector_dims(b.vec)=1024 order by p.id""",
        (game,eid,1796889600,1797494400)).fetchall()
    if len({r[0] for r in rows})!=3 or len(rows)!=3 or {r[2] for r in rows}!=expected:
        raise ValueError("Historical references changed. Stop and review the sample.")
    evidence={f"P{i}":{"text":r[2]} for i,r in enumerate(rows,1)}
    mapping={f"P{i}":r[:2] for i,r in enumerate(rows,1)}
    if players_only or case!="optimization":
        return evidence,mapping
    docs=db.execute("""select id,body from docs where game='1203220' and t<? order by t desc limit 1""",
                    (1797494400,)).fetchall()
    if docs:
        evidence["O1"]={"text":docs[0][1][:300]}
        mapping["O1"]=docs[0][0]
    return evidence,mapping


def execute(ev, *, case="optimization"):
    context=(f"《{CASES[case][1]}》玩家样本仅来自 Steam 过往评论。用中文回答。"
             "不得虚构游戏测试活动、热度趋势或具体故障。无关公告不得作为选题引子。"
             "反馈笼统时，标题点明游戏和问题，角度提出可向玩家追问的具体问题。")
    usage=[]
    def call(prompt,data):
        if len(usage)>=5:
            raise RuntimeError("Call limit reached")
        item={}
        usage.append(item)
        def record(u):
            for k in ("prompt_tokens","completion_tokens","total_tokens"):
                if isinstance(u.get(k),int):
                    item[k]=u[k]
        return llm(context+prompt,data,usage_callback=record)
    def trace(stage,status):
        print(f"[{stage}] {status}",flush=True)
    try:
        result=run(ev,call,trace=trace)
        if not any(c["kind"]=="player" for c in result["claims"]):
            raise ValueError("No player evidence")
        if "历史测试" in pack(result):
            raise ValueError("Unsupported test event in draft")
        return result,usage
    finally:
        print("API calls:",len(usage),"reported tokens:",
              sum(x.get("total_tokens",0) for x in usage),
              "missing usage:",sum("total_tokens" not in x for x in usage))


def review_cached(record,ev,refs):
    if pack(record["refs"])!=pack(refs):
        raise ValueError("Saved references differ from current sample")
    draft=record["draft"]
    check(draft,ev)
    if not any(c["kind"]=="player" for c in draft["claims"]):
        raise ValueError("No player evidence")
    flags=[]
    title=draft["title"]
    if "历史测试" in title:
        flags.append("评论无法证实游戏举办过测试活动")
    if any(word in title for word in ("集中抱怨","引关注","普遍","热议","大量玩家","一致认为")):
        flags.append("小样本无法支持热度或普遍性判断")
    if "O1" in ev and not any(w in ev["O1"]["text"] for w in ("优化","性能","帧率","卡顿")):
        flags.append("公告缺少优化相关关键词，请核对选题关联")
    return flags


def save_result(out,ev,refs,case):
    out.parent.mkdir(exist_ok=True)
    result,usage=execute(ev,case=case)
    with out.open("x",encoding="utf8") as f:
        json.dump(dict(mode="historical_steam_only",approved=False,model="deepseek-flash",
                       players_only="O1" not in ev,case=case,prompt_version=2,
                       utc=datetime.now(timezone.utc).isoformat(),
                       refs=refs,draft=result,usage=usage),
                  f,ensure_ascii=False,indent=2)
    print("PASS: historical pilot, attempts:",result["attempts"])
    for k in ("title","angle","risk"):
        print(k,result[k])
    print("Local file:",out.name)


def batch(db,folder,generate=False):
    pending={}
    seen=set()
    calls=tokens=missing=flagged=0
    for case,only in [("optimization",False),("optimization",True),("balance",True),("community",True)]:
        ev,refs=pilot(db,players_only=only,case=case)
        out=folder/("trial-"+digest(pack([ev,refs]))+".json")
        if out in seen:
            continue
        seen.add(out)
        print("\n",CASES[case][1],case,"含公告" if "O1" in ev else "仅评论")
        if not out.exists():
            pending[out]=(ev,refs,case)
            print("待生成")
            for k,v in ev.items():
                print(k,v["text"])
            continue
        record=json.loads(out.read_text(encoding="utf8"))
        flags=review_cached(record,ev,refs)
        flagged+=bool(flags)
        usage=record["usage"]
        calls+=len(usage)
        tokens+=sum(u.get("total_tokens",0) for u in usage)
        missing+=sum("total_tokens" not in u for u in usage)
        print(record["draft"]["title"])
        print("引用核验通过",len(record["draft"]["claims"]),"条，提示词版本",record.get("prompt_version","未记录"))
        print("复核建议"," / ".join(flags) or "未命中规则，仍需人工审核")
    print(f"已复用 {len(seen)-len(pending)} 份，规则提示 {flagged} 份，待生成 {len(pending)} 份")
    print(f"历史调用 {calls} 次，已记录 {tokens} tokens，缺失用量 {missing} 次")
    if not generate or not pending:
        print("本次未调用 API")
        return
    if input(f"确认允许发送以上待生成样本，最多 {5*len(pending)} 次付费调用？[y/N] ").strip().lower()!="y":
        return
    if not read_key():
        raise SystemExit("No saved key in this account.")
    for out,args in pending.items():
        if not out.exists():
            save_result(out,*args)


def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument("--preview",action="store_true",help="Print inputs without calling the API")
    parser.add_argument("--batch",action="store_true",help="Audit all saved pilots and preview missing inputs offline")
    parser.add_argument("--generate",action="store_true",help="With --batch, confirm generation for missing results")
    parser.add_argument("--case",choices=CASES,
                        help="Balance and community use player excerpts only")
    parser.add_argument("--players-only",action="store_true",help="Exclude official announcements for comparison")
    args=parser.parse_args()
    if args.generate and (not args.batch or args.preview):
        parser.error("--generate requires --batch without --preview")
    if args.batch and (args.case or args.players_only):
        parser.error("--batch includes all cases and both optimization variants")
    args.case=args.case or "optimization"
    os.environ.update(GP_PROVIDER="deepseek",GP_MODEL="deepseek-flash",
                      LANGSMITH_TRACING="false",LANGCHAIN_TRACING_V2="false")
    with closing(PG(local_uri())) as db:
        if args.batch:
            return batch(db,Path(__file__).parent/"exports",args.generate)
        ev,refs=pilot(db,players_only=args.players_only,case=args.case)
    print(CASES[args.case][1],args.case)
    print("Historical Steam pilot / preview only. No request sent yet:")
    for k,v in ev.items():
        print(k,v["text"])
    out=Path(__file__).parent/"exports"/("trial-"+digest(pack([ev,refs]))+".json")
    if out.exists():
        print("Saved result already exists. No API calls.",out.name)
        return
    if args.preview or input("Confirm permitted use of these excerpts, up to 5 paid calls [y/N]: ").strip().lower()!="y":
        return
    if not read_key():
        raise SystemExit("No saved key in this account.")
    save_result(out,ev,refs,args.case)


if __name__=="__main__":
    try:
        main()
    except HTTPError as e:
        raise SystemExit(f"HTTP {e.code}") from None
    except (URLError,TimeoutError):
        raise SystemExit("Network request failed.") from None
    except ValueError as e:
        raise SystemExit("FAIL: "+str(e)) from None
