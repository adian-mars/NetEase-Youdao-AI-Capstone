"""Synthetic IO clause retrieval benchmark. Run from an extracted directory beside GamePulse."""
from pathlib import Path
import json, sys, random, csv, re
from collections import Counter
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'GamePulse'))
queries=['哪个客户可以使用这条视频？','广告可以在哪些国家或地区投放？','推广许可何时生效、到哪一天结束？','是否允许重新剪辑或改编视频？','哪个广告账户可以加热原帖？']
keys=['客户|主体|发行商|广告主|client|advertiser|licensee|publisher','国家|地区|市场|地域|日本|美国|territor|market|country|japan|usa','有效|期限|日期|开始|结束|到期|截至|duration|term|expir|until|valid','二剪|剪辑|改编|修改|改动|edit|alter|adapt|cut','账号|账户|关联|加热|account|boost|link']
# Five answer slots in query order, then distractors. Dash means no matching evidence.
docs="""授权客户为蓝海发行。|投放地区限日本。|授权有效期为1月1日至14日。|二剪须另行书面确认。|加热账户为JP-01。|初稿须在12月18日前交付。|客户在日本设有办公室。|剪辑师由达人自行聘请。
仅星云互动可将成片用于商业推广。|仅可面向新加坡境内受众购买流量。|从双方签署之日算起，满四周自动失效。|须保持成片原貌，禁止删减镜头。|只接受由SG88发起的原帖推广。|款项汇入收款账户SG90。|创作者居住在日本。|发票有效期为30天。
委托方青松游戏独享本次使用许可。|覆盖港澳两地，不含其他区域。|推广自首发日算起持续三十个自然日。|可截取片段但不可替换配音。|媒体端仅放行HK9名下的付费推送。|本次素材共计三十秒。|代理商不得向客户收取剪辑费。|项目群账号为HK8。
本订单明确的广告主为白鹭科技。|只对韩国市场开放。|本次买量窗口从三月一日持续至四月一日。|不允许制作衍生版本。|仅KR2账号获准投流。|韩国分公司的账期为一个月。|发布时间暂定三月一日。|广告账户余额由客户承担。
可投放本片的主体仅为海岸公司。|—|活动许可截至六月三十日。|可修改开头三秒。|有权推广原视频的账户是CA2。|拍摄地点为美国。|日本市场团队负责校对。|剪辑交付日期为五月十日。
本片仅授予远山工作室用于宣传。|可投范围调整为英国全境。|原期限不变，仍至八月底届满。|—|—|联系账号为UK22。|剪辑样片应在七月交付。|客户须承担广告账户相关费用。
The sole licensee is Pine Games.|Ad territory is limited to Japan.|Paid usage is valid until 14 January.|No edits are permitted.|Boosting is restricted to ad account JP-01.|The client pays within 30 days.|The editor works from Singapore.|Delivery is due on 1 January.
Only Amber Studio may promote this footage.|Distribution is confined to viewers in Canada.|Permission lapses six weeks after publication.|Keep every frame intact and do not change the soundtrack.|Only CA19 may sponsor the original post.|The editor invoices the client.|The billing account is CA91.|Production takes place in Japan.
Use of the clip is granted exclusively to Lake Ltd.|Campaigns may run in France and Belgium only.|The flight runs from May 2 through May 20.|Shorter versions require prior sign-off.|FR78 is the only profile cleared for paid amplification.|The contract term for payments is 60 days.|The creator links a personal account for notifications.|The agency pays all editing fees.
The advertiser of record is Northlight.|No paid distribution outside Australia.|Rights lapse at midnight on 30 June.|Cropping is fine but replacing voiceover is forbidden.|The channel owner enabled AU04 for partnership ads.|An Australian editor will deliver three cuts.|The client must confirm the delivery date.|Bank account details expire in July.
—|The UK is the sole approved market.|Usage starts at launch and ends after ten days.|Re-cutting requires separate consent.|Only UK99 is linked for boosting.|The publisher must settle the invoice.|The client sends the script.|The creator lives in Japan.
Orchid is the only brand allowed to run this video.|Reach is restricted to German audiences.|—|Use the original file without any modifications.|—|The payment term is fourteen days.|Please link a bank account to receive funds.|The rough cut is due in September.""".splitlines()
def main():
    original=[d.split('|') for d in docs]
    assert len(original)==12 and all(len(d)==8 for d in original)
    texts=list(dict.fromkeys(queries+[x for d in original for x in d if x!='—']))
    cache=ROOT/'scores.json'
    if '--encode' in sys.argv:
        from gpu_bridge import encode
        vec=dict(zip(texts,encode(texts)))
        scores={q:{t:sum(x*y for x,y in zip(vec[q],vec[t])) for t in texts[5:]} for q in queries}
        cache.write_text(json.dumps(scores,ensure_ascii=False,indent=1),encoding='utf8')
    scores=json.loads(cache.read_text(encoding='utf8'))
    rng=random.Random(17)
    rows=[]
    for i,d in enumerate(original,1):
        pool=[x for x in d if x!='—']
        rng.shuffle(pool)
        for j,q in enumerate(queries):
            kw={x:len(set(re.findall(keys[j],x.lower()))) for x in pool}
            for mode in ['keyword','bge','hybrid']:
                def score(x):
                    return {'keyword':kw[x],'bge':scores[q][x],'hybrid':scores[q][x]+0.05*min(2,kw[x])}[mode]
                rank=sorted([x for x in pool if mode!='keyword' or kw[x]],key=score,reverse=True)
                pos=rank.index(d[j])+1 if d[j] in rank else 0
                rows.append([i,'CN' if i<=6 else 'EN',q,mode,d[j],pos,*((rank+['',''])[:2])])
    with (ROOT/'retrieval.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['doc','language','query','method','reference','rank_or_zero','first','second']);w.writerows(rows)
    for lang in ['CN','EN','ALL']:
        for m in ['keyword','bge','hybrid']:
            a=[r for r in rows if r[3]==m and (lang=='ALL' or r[1]==lang)]
            print(lang,m,sum(r[4]!='—' for r in a),sum(r[5]==1 for r in a),sum(r[5] in (1,2) for r in a),sum(r[4]=='—' and bool(r[6]) for r in a))
if __name__=='__main__': main()
