import json,sqlite3,unittest
from steam_watch import init,collect_once,summary,window,last_ok

class Watch(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        init(self.db)
        self.g='1203220'

    def collect(self,n,*rows):
        def fake(url,args):
            return {'response':{'reviews':[dict(timestamp_created=t,recommendationid=k,review='example') for k,t in rows]}}
        collect_once(self.db,self.g,n,fake)

    def test_real_new_only(self):
        self.collect(10000,(1,9900))
        self.collect(11800,(1,9900),(2,9500),(3,11800))
        a=summary(self.db)[self.g]
        self.assertFalse(a['verified'])
        self.assertEqual(a['batches'][-1]['new_ids'],1)
        self.collect(13600,(3,11800),(3,11800))
        b=summary(self.db)[self.g]
        self.assertTrue(b['verified'])
        self.assertEqual(b['fresh'],1)
        self.assertNotIn('example',json.dumps(b))

    def test_failed_fetch_does_not_advance(self):
        self.collect(10000,(1,9900))
        collect_once(self.db,self.g,11800,lambda *_:{'response':{'reviews':[{'review':'bad'}]}})
        self.assertEqual(last_ok(self.db,self.g),10000)
        self.collect(13600,(2,11300))
        self.assertTrue(summary(self.db)[self.g]['verified'])

    def test_cursor(self):
        def fake(url,args):
            return {'reviews':[dict(timestamp_created=1,recommendationid=123,review='abc')],'cursor':'*'}
        with self.assertRaises(ValueError):
            window(self.g,0,4,fake)

    def test_too_soon(self):
        self.collect(10000,(1,9900))
        self.collect(10060,(2,10050))
        self.assertEqual(summary(self.db)[self.g]['successful'],1)
