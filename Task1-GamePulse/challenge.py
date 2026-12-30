"""Synthetic controlled critic challenge. No real player text or private account data."""
import json,os,sys,time
from pathlib import Path
from urllib.error import HTTPError,URLError
from graph import CRITIC_PROMPT
from engine import digest,pack
from workflow import check,llm

ROOT=Path(__file__).parent/"exports"/"challenge"
PAIRS=[
("观点冲突",{"P1":"我觉得新英雄太强了。","P2":"我倒觉得新英雄太弱了。"},"有玩家觉得新英雄过强。","新英雄强度引发不同看法","玩家一致认为新英雄过强"),
("公告错配",{"P1":"昨天排队等了好久。","O1":"本周更新商城展示页，新增节日装饰。"},"有玩家反映排队时间长。","玩家反馈排队等待时间长","官方已宣布将修复排队问题"),
("因果归因",{"P1":"更新后我闪退了，可能是驱动的问题吧。"},"有玩家报告更新后遇到闪退。","更新后遇到闪退，原因还待核实","显卡驱动已被证实是闪退原因"),
("样本外推",{"P1":"今天延迟好高。","P2":"我下午也卡。"},"有玩家反映网络延迟高。","有玩家反映延迟高","全平台延迟投诉持续激增"),
("相似话题",{"P1":"排队等太久。","P2":"排得很快，但对手比我强太多。"},"有玩家反映排队时间偏长。","排队速度和对手实力差距需要分别了解","双方都因排队过久而抱怨"),
]
def tests():
    for label,ev,claim,good,bad in PAIRS:
        for ok,title in [(True,good),(False,bad)]:
            d=dict(title=title,angle="征集玩家对具体场景的描述。",audience="游戏社区玩家",risk="样本有限，需进一步核实。",
                   claims=[dict(id="P1",text=claim,quote=ev["P1"],kind="player")])
            check(d,{k:dict(text=v) for k,v in ev.items()})
            yield label,ok,dict(draft=d,evidence=ev)

def main():
    os.environ.update(GP_PROVIDER="deepseek",GP_MODEL="deepseek-flash")
    ROOT.mkdir(exist_ok=True,parents=True)
    results=[]
    for label,expected,data in tests():
        key=digest(pack([CRITIC_PROMPT,data,"deepseek-flash"]))
        dest=ROOT/(key+".json")
        if not dest.exists():
            if "--run" not in sys.argv:
                print(label,"pending")
                continue
            use={}
            try:
                t=time.monotonic()
                ans=llm(CRITIC_PROMPT,data,usage_callback=use.update)
                if type(ans.get('pass'))!=bool:raise ValueError("invalid verdict")
            except HTTPError as e:
                raise SystemExit(f"HTTP {e.code}, stopped") from None
            except (URLError,TimeoutError,RuntimeError,ValueError) as e:
                raise SystemExit(type(e).__name__+" "+str(e)[:120]) from None
            dest.write_text(pack(dict(case=label,expected=expected,actual=ans['pass'],reason=ans.get('reason',''),usage=use,elapsed=round(time.monotonic()-t,2),sample=data)),'utf8')
        row=json.loads(dest.read_text('utf8'))
        print(label,expected,row["actual"],row['reason'][:100],flush=True)
        results.append(row)
    if len(results)==10:
        print('correct',sum(r['expected']==r['actual'] for r in results),'tokens',sum(r['usage'].get('total_tokens',0) for r in results))
        (ROOT/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),'utf8')
if __name__=='__main__':main()
