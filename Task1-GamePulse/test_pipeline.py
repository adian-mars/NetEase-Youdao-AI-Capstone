import unittest
from engine import *
from main import seed,DEMO_END as T
from sources import collect,sync
from workflow import propose,review,register,evidence,generate,check

G="2767030"


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.db=connect(":memory:")
        seed(self.db)
        self.g=analyze(self.db,G,T,q95=100)[0]

    def tearDown(self):
        self.db.close()

    def test_merge(self):
        self.assertEqual(self.g["d"],30)
        self.assertEqual(len(self.g["languages"]),2)
        self.assertEqual(len(self.g["sources"]),2)
        self.assertEqual(self.g["phase"],"上升")
        self.assertEqual(self.g["score"],88.5)

    def test_split(self):
        a,b=analyze(self.db,G,T)
        self.assertNotEqual(a["eid"],b["eid"])
        self.assertNotEqual(a["eid"],analyze(self.db,"1203220",T)[0]["eid"])

    def test_no_double(self):
        seed(self.db)
        self.assertEqual(self.db.execute("select count(*) from posts").fetchone()[0],68)

    def test_outage(self):
        self.db.execute("delete from runs where src='sky'")
        g=analyze(self.db,G,T,q95=100)[0]
        self.assertEqual(g["phase"],"缺源")
        self.assertIsNone(g["score"])
        with self.assertRaises(ValueError):
            propose(self.db,g)

    def test_phase(self):
        self.assertEqual(phase(2,1,True,""),"样本少")
        self.assertEqual(phase(5,10,True,"衰退待确认"),"衰退")
        self.assertEqual(phase(10,2,True,""),"上升待确认")

    def test_approval(self):
        key=propose(self.db,self.g)
        self.assertEqual(propose(self.db,self.g),key)
        with self.assertRaises(ValueError):
            review(self.db,key,"export")
        review(self.db,key,"approved","checked")
        self.assertIn("proposal",review(self.db,key,"export"))
        with self.assertRaises(ValueError):
            review(self.db,key,"approved","twice")

    def test_stale(self):
        key=propose(self.db,self.g)
        ingest(self.db,G,"sky",("0",T-9*H,T+1,"zh","已修改","x"))
        with self.assertRaises(ValueError):
            review(self.db,key,"approved","stale")

    def test_future(self):
        url="https://www.marvelrivals.com/gameupdate/test"
        register(self.db,G,T+10,url,"排队等待")
        self.assertFalse(any(k.startswith("O") for k in evidence(self.db,self.g)))
        register(self.db,G,T-10,url,"排队等待")
        self.assertTrue(any(k.startswith("O") for k in evidence(self.db,self.g)))

    def test_retry(self):
        ev=evidence(self.db,self.g)
        good=generate(self.g,ev)
        bad={**good,"claims":[dict(id="fake")]}
        responses=iter([{},bad,good,{"pass":True}])
        d=generate(self.g,ev,lambda p,x:next(responses))
        self.assertEqual(d["attempts"],2)
        with self.assertRaises(ValueError):
            check(bad,ev)

    def test_stop(self):
        ev=evidence(self.db,self.g)
        good=generate(self.g,ev)
        responses=iter([{},good,{"pass":False},good,{"pass":False}])
        with self.assertRaises(ValueError):
            generate(self.g,ev,lambda p,x:next(responses))

    def test_steam(self):
        r=dict(recommendationid="1",author={"steamid":"123"},timestamp_created=10,
               timestamp_updated=11,language="english",review="queue")
        pages=iter([{"response":{"reviews":[r],"cursor":"A+"}},{"response":{"reviews":[]}}])
        self.assertEqual(len(list(collect(G,"steam",0,T,lambda *_:next(pages)))),1)

    def test_sky(self):
        def sky(url,params):
            return {"posts":[dict(record={"text":params["q"]+" queue","createdAt":"2026-01-01T00:00:00Z"},
                                  uri="at://did:plc:test/app.bsky.feed.post/abc")]}
        self.assertEqual(len(list(collect(G,"sky",0,T,sky))),3)

    def test_truncated(self):
        def fail(*args):
            return {"posts":[dict(record={"text":"unrelated"},uri="")],"cursor":"repeat"}
        with self.assertRaises(ValueError):
            list(collect(G,"sky",0,T,fail))

    def test_time_split(self):
        from sources import sky_windows,iso
        def page(url,args):
            if args["since"]==iso(0) and args["until"]==iso(600):
                return {"posts":[{}]*100,"cursor":"full"}
            return {"posts":[args["since"]]}
        self.assertEqual(list(sky_windows("test",0,600,page)),[iso(0),iso(300)])

    def test_free_review_filter(self):
        def page(url,args):
            self.assertEqual(json.loads(args["input_json"])["purchase_type"],1)
            return {"response":{"query_summary":{"num_reviews":0}}}
        self.assertEqual(list(collect(G,"steam",0,T,page)),[])

    def test_no_checkpoint(self):
        import contextlib,io
        def fail(*args):
            raise TimeoutError()
        with contextlib.redirect_stdout(io.StringIO()):
            sync(self.db,T+8*H,fail)
        self.assertFalse(covered(self.db,G,T+8*H))

    def test_baseline(self):
        self.assertTrue(promotion("sky","NARAKA #TwitchDrops"))
        self.assertFalse(promotion("sky","NARAKA matchmaking feels unfair"))
        self.assertEqual(topic("queuing up for rank"),"排队等待")
        self.assertEqual(mood("Great but unfair"),"混合")
