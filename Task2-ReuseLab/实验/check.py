"""Offline decision fixtures. Only confirmed structured inputs enter this function."""
from datetime import date, datetime, timedelta
from pathlib import Path
import csv, json
base=dict(client='发行组',asset='A17',account='JP-01',market='JP',mode='original',start='2027-01-01',end='2027-01-14',
          doc_client='发行组',doc_asset='A17',doc_account='JP-01',markets=['JP'],valid_from='2027-01-01',valid_to='2027-01-14',
          confirmed=True,quote_verified=True,conflict=False,active=True,observed='2026-12-17T09:00:00+09:00')
now=datetime.fromisoformat('2026-12-17T10:00:00+09:00')
def evaluate(x,clock=now):
    if any(x.get(k) in (None,'',[]) for k in base):return ['MISSING']
    bad=[]
    if x['confirmed'] is not True or x['quote_verified'] is not True:bad.append('EVIDENCE')
    if x['conflict'] is not False:bad.append('CONFLICT')
    for k in ['client','asset','account']:
        if x[k]!=x['doc_'+k]:bad.append(k.upper())
    if not isinstance(x['markets'],list) or x['market'] not in x['markets']:bad.append('MARKET')
    if x['mode']!='original':bad.append('MANUAL')
    if x['active'] is not True:bad.append('REVOKED')
    try:
        age=clock-datetime.fromisoformat(x['observed'])
        if not timedelta(0)<=age<timedelta(hours=24):bad.append('STALE')
        a,b,c,d=(date.fromisoformat(x[k]) for k in ['valid_from','start','end','valid_to'])
        if b>c or a>d:bad.append('INVALID')
        elif b<a or c>d:bad.append('DATE')
    except (TypeError,ValueError):bad.append('INVALID')
    return bad
cases=[
('原片全期',{},''),('首日单日',dict(end='2027-01-01'),''),('尾日单日',dict(start='2027-01-14'),''),
('延期后全期',dict(end='2027-01-21',valid_to='2027-01-21'),''),
('观察23小时59分',dict(observed='2026-12-16T10:01:00+09:00'),''),
('授权包含多个市场',dict(markets=['US','JP']),''),
('晚一天',dict(end='2027-01-15'),'DATE'),('早一天',dict(start='2026-12-31'),'DATE'),
('倒置',dict(start='2027-01-15'),'INVALID'),('非法日期',dict(end='2027-02-30'),'INVALID'),
('错账户',dict(account='JP-02'),'ACCOUNT'),('错主体',dict(client='代理组'),'CLIENT'),('错素材',dict(asset='A18'),'ASSET'),
('延期但错市场',dict(market='US',valid_to='2027-01-21'),'MARKET'),
('二剪专项',dict(mode='edit'),'MANUAL'),('未确认',dict(confirmed=False),'EVIDENCE'),('原文不匹配',dict(quote_verified=False),'EVIDENCE'),
('缺客户依据',dict(doc_client=None),'MISSING'),('冲突未裁定',dict(conflict=True),'CONFLICT'),
('已撤权',dict(active=False),'REVOKED'),('观察满24小时',dict(observed='2026-12-16T10:00:00+09:00'),'STALE'),
('未来时间',dict(observed='2026-12-17T11:00:00+09:00'),'STALE'),
('二剪且超期',dict(asset='A17-C15',mode='edit',end='2027-01-21'),'ASSET MANUAL DATE'),
('市场和账户均不匹配',dict(market='US',account='US-01'),'ACCOUNT MARKET')]
if __name__=='__main__':
    with Path(__file__).with_name('decisions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['场景','相对默认值变更','预期原因','实际原因','一致'])
        for label,patch,expected in cases:
            actual=' '.join(evaluate(base|patch))
            w.writerow([label,json.dumps(patch,ensure_ascii=False),expected or 'SUBMIT',actual or 'SUBMIT',actual==expected])
            if actual!=expected:raise AssertionError(label)
    print(len(cases),'decision tests passed')
