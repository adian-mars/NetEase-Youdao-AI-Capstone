import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
from engine import connect
from graph import check_aspect,run,CRITIC_PROMPT
from sources import sync
from sync_audit import inspect

class Regression(unittest.TestCase):
    def test_aspect(self):
        ev={'P1':'Très mal optimisé. Sinon, il est cool.','P2':'优化太差了'}
        bad=dict(title='性能优化体验两面',angle='呈现正反评价')
        with self.assertRaises(ValueError):check_aspect(bad,ev)
        check_aspect(dict(title='性能优化',angle='两人都批评优化，一人另肯定游戏特色'),ev)
        check_aspect(bad,dict(ev,P2='优化很好'))
        check_aspect(dict(title='社区氛围',angle='正反评价'),ev)

    def test_retry(self):
        attempts=[]
        def model(p,x):
            if p==CRITIC_PROMPT:return {'pass':True}
            if 'evidence' not in x:return {}
            attempts.append(x['feedback'])
            return dict(title='性能优化体验两面' if len(attempts)==1 else '性能优化遭批评',
              angle='征集配置',risk='待查',audience='玩家',claims=[dict(id='P1',text='优化差')])
        r=run({'P1':{'text':'优化太差了'}},model,local=True)
        self.assertEqual(r['attempts'],2)
        self.assertIn('性能',attempts[-1])

    def test_new_and_backfill(self):
        db=connect(':memory:')
        self.addCleanup(db.close)
        def collect(g,s,start,end,fetch):
            if s!='steam':return []
            def row(k,t,text):return (k,t,end,'en',text,'link')
            if end==10000:return [row('a',9000,'ok')]
            if end==12000:return [row('a',9000,'edit'),row('b',9500,'late')]
            return [row('c',13000,'new'),row('c',13000,'new')]
        with patch('sources.collect',collect),redirect_stdout(StringIO()):
            sync(db,10000);sync(db,12000)
            r=inspect(db)[0]
            self.assertFalse(r['verified'])
            self.assertEqual(r['last_batch']['edited'],1)
            sync(db,14000)
            r=inspect(db)[0]
            self.assertTrue(r['verified'])
            self.assertEqual(r['last_batch']['unchanged'],1)
            self.assertEqual(r['new_since_previous'],1)
