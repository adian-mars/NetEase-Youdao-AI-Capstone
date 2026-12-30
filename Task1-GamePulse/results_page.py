from pathlib import Path
import json,html
from evidence_rules import headline_issue
from challenge import ROOT,tests,CRITIC_PROMPT,digest,pack
from zipfile import ZipFile,ZIP_DEFLATED
def build():
    lines=[]
    for name,expected,data in tests():
        key=digest(pack([CRITIC_PROMPT,data,"deepseek-flash"]))
        f=ROOT/(key+".json")
        r=json.loads(f.read_text("utf8")) if f.exists() else {}
        verdict=("放行" if r["actual"] else "拦截") if r else "无结果"
        issue=headline_issue(data["draft"]["title"],data["evidence"])
        rule="离线规则 · "+("拦截，"+issue if issue else "放行")
        lines.append("<details><summary>"+name+" · "+("对照" if expected else "错误标题")+"　"+verdict+"</summary><b>"+html.escape(data['draft']['title'])+"</b><p>"+html.escape(" / ".join(data['evidence'].values()))+"</p><p>"+html.escape(r.get('reason','未纳入评分'))+"</p><p>"+rule+"</p></details>")
    base=Path('exports/comparison/GamePulse_Ablation.html').read_text('utf8').split('<small>建议保留')[0]
    page=base+"""<h3>合成压力测试 · 7 / 10 有记录</h3><section><p>同一场景只替换标题。预设错误的三条均被拒绝，预设正确的四条均获放行。点击查看输入和模型说明。另列的离线规则是针对已知题目的回归检查，不计入模型成绩。</p>"""+''.join(lines)+"""</section><h3>400 条参考标签 · 留出组 160 条</h3><section><p>当前词表和旧词表对比，52 条单主题评论的配对 F1 从 0.314 升至 0.410，新增误合并 7 对。46 条查询有相关结果。</p><table><tr><th>方法</th><th>MRR@3</th><th>Hit@3</th></tr><tr><td>BM25</td><td>0.449</td><td>58.7%</td></tr><tr><td>BGE</td><td>0.471</td><td>56.5%</td></tr><tr><td>混合排序</td><td>0.504</td><td>54.3%</td></tr></table><small>模型整理的宽话题标签，仅用于探索性比较。数据不代表独立人工验收。</small></section></html>"""
    page=page.replace('</html>',"""<h3>历史数据回放与跨平台去重 · 12 月 28 日</h3>
<section><p>把已归档的七天 Steam 数据切为七个日批次，每轮回查两小时。以下结果来自内存数据库，不能证明线上连续运行。</p>
<table><tr><th>游戏</th><th>累计读入</th><th>重叠</th><th>独立原帖</th></tr>
<tr><td>漫威争锋</td><td>1,299</td><td>64</td><td>1,235</td></tr>
<tr><td>永劫无间</td><td>136</td><td>12</td><td>124</td></tr></table>
<details><summary>为什么两个平台只能算一份证据？</summary>
<p>12 月 15 日的一条漫威争锋长评同时出现在 Steam 和 Backloggd。规范化后的 512 个字符相同。保留两处出处，不重复计算独立反馈，也不推断作者身份。</p></details>
<details><summary>同话题能否归为同一次更新？</summary><p>45 组配对中 40 组跨期，1 组为边界日，4 组同周。四组均未同时识别到相同对象、动作和版本号，仍按话题呈现。窄词表可能漏检。</p></details>
<details><summary>未完成向量编码时如何复核？</summary><p>82 个扩展组合全部进行了 BM25 和字符三元组 TF-IDF 排序。在 39 个尚无 BGE 向量的组合中，两种排序有 8 组指向同一原帖，仅进入人工复核队列。方法一致不等于正确。</p></details>
<p>针对已知题目追加的标题规则在 10 例合成回归中放行 5 条对照，拦截 5 条错误标题。模型仍只有 7 条结果，不能混合计分。</p></section></html>""")
    Path("GamePulse_Results.html").write_text(page,"utf8")
    with ZipFile("GamePulse_Static.zip","w",ZIP_DEFLATED) as z:
        z.write("GamePulse_Guest.html","index.html")
        z.write("GamePulse_Cross.html")
        z.write("GamePulse_Cases.html")
        z.write("GamePulse_Talk.html","talk.html")
        z.write("GamePulse_Results.html","results.html")
if __name__=="__main__":build()
