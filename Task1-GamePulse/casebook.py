"""Internal evidence notes only. Never insert a proposal or trigger a model."""
from datetime import datetime,timezone,timedelta
import json
from collections import Counter

ACTIONS={
"对局公平":("核查玩家对匹配公平性的反馈","分别收集段位、模式、对局时段和双方水平差异，区分实力差距与等待过长。","无法从反馈推断系统故意操纵胜负或修改了匹配算法。"),
"游戏崩溃":("整理游戏崩溃复现信息","收集平台、版本、发生场景、错误码及是否触发离局处罚，转交技术支持。","崩溃原因、补丁影响和处罚机制仍待官方核实。"),
"作弊":("核查异常对局线索","征集对局编号及可核查的异常片段，不公开指认具体玩家。","玩家举报不能证明作弊成立。"),
"排队等待":("核查排队时长","按模式和区服记录开始与匹配成功时间。","缺少服务器侧时长分布，不能代表所有玩家。")
}

def localtime(t):
    return datetime.fromtimestamp(t,timezone(timedelta(hours=8))).isoformat(timespec="minutes")


def casebook(db):
    end=db.execute("select max(stop) from runs where status='ok' and src in ('steam','sky')").fetchone()[0]
    if not end:
        return []
    end=end//3600*3600
    cards=[]
    for row, in db.execute("select data from snapshots where t=? order by eid",(end,)):
        g=json.loads(row)
        if g["model"]!="refined" or g["d"]<3:
            continue
        items=[]
        for key,x in g["items"].items():
            if db.execute("select rev from posts where id=?",(key,)).fetchone()!=(x["rev"],):
                continue
            items.append(dict(src=x["src"],lang=x["lang"],at=localtime(x["t"]),text=x["text"],url=x["url"]))
        if len(items)!=g["d"]:
            continue
        docs=[dict(at=localtime(t),text=s,url=url) for t,s,url in db.execute(
            "select t,body,url from docs where game=? and t<? order by t desc limit 3",(g["game"],end))]
        title,action,limit=ACTIONS.get(g["topic"],("收集可复核反馈","核对样本与来源。","原因未核实。"))
        cards.append(dict(title=title,action=action,limit=limit,game=g["game"],phase=g["phase"],
            start=localtime(end-86400),end=localtime(end),items=items,docs=docs,
            sources=dict(Counter(x["src"] for x in items)),official_status="仅列同期公告背景，未认定为原因证据",
            mode="历史规则观察",can_approve=False))
    return sorted(cards,key=lambda c:-len(c["items"]))
