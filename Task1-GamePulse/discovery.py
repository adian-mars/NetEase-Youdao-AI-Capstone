"""Additional bilingual topic rules for broad discovery, separate from event identity."""
import re
EXTRA={
 "账号与封禁":r"封禁|封号|被封|号封|盗号|登录|登入|登不|验证|账号异常|\b(?:banned|suspended|suspension|login|account ban)\b",
 "对局公平":r"\b(?:elo|smurfs?|smurfing|steamrolled|match ?making)\b|炸鱼|炸魚|匹配.{0,12}(?:小时|小時)|段位差",
 "平衡性":r"\b(?:nerf|buff)(?:s|ed|ing)?\b|\b(?:unbalanced|overpowered|underpowered)\b|加强|削弱|强度|不平衡",
 "性能优化":r"幀率|帧数|配置|显卡|\b(?:cpu|gpu|frame ?rates?|optimi[sz]\w*|runs like ass|run it|gra(?:ph|f)ics card)\b",
 "网络与服务器":r"服务器|伺服器|斷線|\bservers?\b",
 "学习门槛":r"新手|上手|入坑难|入门难|learning curve|new (?:or returning )?players|newbs?|beginners?|not too hard",
 "抽取概率与奖励":r"爆率|抽卡|抽奖|抽箱|保底|機率|掉率|loot boxes|drop rates?",
 "作弊与举报":r"开挂|举报系统|作弊|外挂|anti.cheat",
 "社区氛围":r"racial slurs|\btoxicity\b|口吐芬芳|嘴臭|辱骂",
 "组队与协作":r"\b(?:teammates?|teamwork|team comp|with friends|with the wife|solo queue|play this game solo)\b|组队|队友|团队配合|开黑",
 "付费定价":r"\b(?:free|money|microtransactions?|battle ?pass|pay to win)\b|氪金|坑钱|付费",
 "排位系统":r"排位|\branked\b",
 "版本与更新":r"更新|下载进度|\b(?:patches|updates?|updating)\b",
 "美术与外观":r"皮肤|外观|美术|画质|画面|\b(?:graphics|gooner|skins?|visuals?)\b",
 "角色与阵容":r"\b(?:bucky|black panther|scarlet witch|deadpool|ultron|jeff|doom|loki|emma frost|spider.?man|black widow|characters?|heroes)\b|英雄|角色",
 "玩法机制":r"振刀|连招|钩锁|战斗系统|玩法|\b(?:gameplay|melee|combat|hero shooter|every match is different|casual and competitive)\b",
 "运营与策划":r"运营|策划|网易|\b(?:devs|developers)\b",
 "玩家数量":r"多点人|在线人数|没人玩|player count",
 "功能异常":r"失效|\bbugs?\b|灵敏度",
}
def expanded(text,base):
    return base(text) or next((k for k,v in EXTRA.items() if re.search(v,text,re.I)),None)
