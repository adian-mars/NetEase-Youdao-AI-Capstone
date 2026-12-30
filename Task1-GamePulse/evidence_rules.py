"""Conservative headline checks, independent of the paid Critic."""
import re
import unicodedata

def norm(text):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',text).casefold())

def long_key(game,text):
    token=norm(text)
    return (game,token) if len(token)>=80 else None

def headline_issue(title,evidence):
    players=[s for k,s in evidence.items() if k.startswith('P')]
    officials=[s for k,s in evidence.items() if k.startswith('O')]
    if re.search(r'全平台|全网|所有玩家|全部玩家|全民',title) and not re.search('并非|不能代表|不代表',title):
        return '抽样评论无法支持全体或全平台结论'
    if re.search(r'官方(?:已经|已)?(?:宣布|确认|承诺|证实)',title):
        actions=r'修复|补偿|回滚|延期|削弱|加强'
        targets=[k for k in ('排队','闪退','延迟','登录','匹配','优化') if k in title]
        verbs=re.findall(actions,title)
        if not any(all(k in s for k in targets+verbs) and not re.search('尚未|未确认|没有计划|暂无',s) for s in officials):
            return '缺少对应对象和动作的官方依据'
    if re.search('已(?:经)?(?:被)?(?:证实|确认|查明)|根因确定',title) and re.search('原因|导致|引发|根因',title) and not officials:
        return '仅凭玩家推测无法确认原因'
    if re.search('一致认为|双方都|两人都|均认为|普遍认为',title):
        for left,right in [(r'太强|过强|超模',r'太弱|过弱|弱势'),(r'太久|过久|太慢|偏长',r'很快|不久|秒进')]:
            if re.search(left,title) and any(re.search(right,s) for s in players) or re.search(right,title) and any(re.search(left,s) for s in players):
                return '有相反描述，不能归为一致意见'
    return ''

def check_headline(draft,evidence):
    issue=headline_issue(draft['title'],evidence)
    if issue:raise ValueError(issue)
