import unittest
from unittest.mock import patch
from engine import connect,topic,analyze
from main import seed,DEMO_END
from casebook import casebook
from prepare_review import schema,CAMPAIGN


class Audit(unittest.TestCase):
    def setUp(self):
        self.db=connect(":memory:")
        self.addCleanup(self.db.close)
        seed(self.db)
        schema(self.db)

    def test_ambiguous_terms(self):
        for text in ["costume","wrapping","developing","人机客服","waiting for assets","heal bot","crashout"]:
            self.assertEqual(topic(text,"refined"),"",text)
        self.assertEqual(topic("The game keeps crashing"),"游戏崩溃")
        self.assertEqual(topic("Ranked queue takes too long"),"排队等待")

    def test_observation_only(self):
        self.db.execute("delete from runs where src='sky'")
        analyze(self.db,"2767030",DEMO_END,"refined")
        cards=casebook(self.db)
        self.assertTrue(cards)
        self.assertTrue(all(x["phase"]=="缺源" and not x["can_approve"] for x in cards))
        self.assertEqual(self.db.execute("select count(*) from drafts").fetchone()[0],0)
        self.db.execute("update posts set rev='changed'")
        self.assertEqual(casebook(self.db),[])

    def test_new_model_isolation(self):
        before=self.db.execute("select * from parts order by pid,seq").fetchall()
        analyze(self.db,"2767030",DEMO_END,"refined")
        self.assertEqual(before,self.db.execute("select * from parts order by pid,seq").fetchall())

    def test_review(self):
        try:
            from review_app import Label,save,score,HTTPException
        except ImportError:
            self.skipTest("FastAPI needed for annotation")
        rows=self.db.execute("select id,rev from posts where game='2767030' and body like 'Ranked%' limit 2").fetchall()
        for i,(pid,rev) in enumerate(rows):
            self.db.execute("insert into review_set values(?,?,?,?,?)",(CAMPAIGN,pid,rev,"dev",i+1))
            x=Label(rev=rev,state="单一话题",mood="负面",event="排位等待时间过长",need="")
            save(self.db,i+1,x)
            with self.assertRaises(HTTPException):
                save(self.db,i+1,x)
        self.assertEqual(score(self.db,"dev","local")["pair_f1"],1)
        self.assertIsNone(score(self.db,"holdout","local")["pair_f1"])
        self.assertIsNone(score(self.db,"dev","bge")["pair_f1"])
