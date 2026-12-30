"""Use the same nodes for LangGraph execution and zero-dependency regression tests."""
from typing import TypedDict
from workflow import check
from evidence_rules import check_headline
import re


CRITIC_PROMPT=('审查每项主张与对应原文、标题及归因。仅O开头为官方。玩家感受不能证明因果。'
                         '区分拟议行动与事实陈述。若有错误，指出具体字段及理由。'
                         '只返回 JSON {"pass":true,"reason":"简短理由"}，pass 必须是布尔值。拒绝时填 false。')

class State(TypedDict,total=False):
    insight:dict
    draft:dict
    attempt:int
    failure:str
    retry_critic:bool


def check_aspect(draft, excerpts):
    """Conservative regression guard for mixed sentiment about performance."""
    angle = draft["title"] + " " + draft["angle"]
    if not re.search(r"性能|优化|帧率|流畅", angle):
        return
    if not re.search(r"两面|褒贬|正反|有好有坏|分歧|正面.{0,12}负面|负面.{0,12}正面|好评.{0,8}差评", angle):
        return
    negative = r"(?:性能|优化|帧率).{0,8}(?:差|糟|烂|低)|(?:poorly|badly|mal) optimi[sz]|(?:poor|bad|awful) optimi[sz]"
    positive = r"(?:性能|优化|帧率).{0,6}(?:不错|很好|出色|稳定)|(?:well|bien|great|good) optimi[sz]"
    items = [s for k,s in excerpts.items() if k.startswith("P")]
    if items and all(re.search(negative,s,re.I) for s in items) and not any(
            re.search(positive,s,re.I) for s in items):
        raise ValueError("请分别说明性能评价和其他优点。没有明确的性能好评时，不要把优化写成正反两面。")


def run(ev,model,local=False,trace=None):
    excerpts={k:v["text"][:600] for k,v in ev.items()}
    def log(stage,status):
        if trace:
            trace(stage,status)

    def failed(stage,reason,retry_critic=False):
        reason=re.sub(r"(?i)sk-[a-z0-9_-]+","[redacted]",str(reason))
        msg=stage+": "+" ".join(reason.split())[:280]
        log(stage,msg)
        return {"failure":msg,"retry_critic":retry_critic}

    def insight(state):
        try:
            result=model('分析抽样观点，区分不同场景、玩家描述与官方公告。时间相关不能证明因果。缺少信息写未知，不补充具体故障、场景或玩家诉求。只返回 JSON 对象，needs、counter、moods、unknown 各用一句话概括。',excerpts)
        except ValueError as e:
            raise ValueError("Insight: "+str(e)) from None
        log("Insight","OK")
        return {"insight":result}

    def strategy(state):
        args=dict(evidence=excerpts,insight=state["insight"],feedback=state.get("failure",""),
                  previous=state.get("draft",{}))
        prompt=('拟中文运营选题，返工时根据 feedback 修正失败项。仅返回 JSON，格式为'
                '{"title":"标题","angle":"拟采取的行动","risk":"不确定性","audience":"受众",'
                '"claims":[{"id":"原始证据键","text":"这条原文直接支持的事实"}]}。'
                'claims 给出一至三条独立主张。每项只能绑定一个 evidence 中的原始键，原文和来源类型由程序补齐。'
                '所有字段均为字符串，claims 除外。仅 id 中可有数字。正文不得写证据编号、链接、统计数字。'
                '区分个别玩家感受和官方事实。不要断言整体趋势、原因、承诺或修复时间。')
        try:
            d=model(prompt,args)
        except ValueError as e:
            return {"draft":{},"attempt":state.get("attempt",0)+1,**failed("Strategy JSON",e)}
        log("Strategy","OK")
        return {"draft":d,"attempt":state.get("attempt",0)+1,"failure":"","retry_critic":False}

    def critic(state):
        if state.get("failure") and not state.get("retry_critic"):
            return {"failure":state["failure"],"retry_critic":False}
        attempt=state["attempt"]+int(state.get("retry_critic",False))
        try:
            d=state["draft"]
            claims=d.get("claims") if isinstance(d,dict) else None
            if isinstance(claims,list):
                for c in claims:
                    k=c.get("id") if isinstance(c,dict) else None
                    if isinstance(k,str) and k in excerpts:
                        c.setdefault("quote",excerpts[k])
                        c.setdefault("kind","official" if k.startswith("O") else "player")
            check(d,{k:{"text":v} for k,v in excerpts.items()})
            check_aspect(d,excerpts)
            check_headline(d,excerpts)
        except (KeyError,TypeError,ValueError,AttributeError) as e:
            return failed("Evidence",e)
        log("Evidence","OK")
        try:
            result=model(CRITIC_PROMPT,
                         dict(draft=d,evidence=excerpts))
            if not isinstance(result,dict) or type(result.get("pass")) is not bool:
                raise ValueError("pass must be a JSON boolean")
        except ValueError as e:
            return {"attempt":attempt,**failed("Critic JSON",e,True)}
        if not result["pass"]:
            return {"attempt":attempt,**failed("Critic rejected",result.get("reason") or "unsupported")}
        log("Critic","OK")
        return {"failure":"","attempt":attempt,"retry_critic":False,"draft":d}

    def route(s):
        if s["failure"] and s["attempt"]<2 and s.get("retry_critic"):
            return "critic"
        return "strategy" if s["failure"] and s["attempt"]<2 else "finish"

    if local:
        result=insight({})
        while True:
            if not result.get("retry_critic"):
                result.update(strategy(result))
            result.update(critic(result))
            if route(result)=="finish":
                break
    else:
        from langgraph.graph import StateGraph,START,END
        graph=StateGraph(State)
        graph.add_node("insight_node",insight)
        graph.add_node("strategy",strategy)
        graph.add_node("critic",critic)
        graph.add_edge(START,"insight_node")
        graph.add_edge("insight_node","strategy")
        graph.add_edge("strategy","critic")
        graph.add_conditional_edges("critic",route,{"strategy":"strategy","critic":"critic","finish":END})
        result=graph.compile().invoke({"attempt":0})
    if result["failure"]:
        raise ValueError(result["failure"])
    return {**result["draft"],"insight":result["insight"],"attempts":result["attempt"]}
