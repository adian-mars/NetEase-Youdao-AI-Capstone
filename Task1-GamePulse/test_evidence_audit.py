from unittest import TestCase
from unittest.mock import Mock
from challenge import tests
from cross_platform import START,search
from evidence_audit import classify,replay
from evidence_rules import headline_issue,long_key
from sparse_control import unit,features

class EventTests(TestCase):
    def test_known_challenges(self):
        for name,expected,data in tests():
            with self.subTest(name=name,expected=expected):
                self.assertEqual(not headline_issue(data["draft"]["title"],data["evidence"]),expected)

    def test_official_action(self):
        title="官方宣布修复闪退"
        self.assertFalse(headline_issue(title,{"O1":"修复了启动闪退"}))
        self.assertTrue(headline_issue(title,{"O1":"目前没有计划修复闪退"}))

    def test_version(self):
        b=dict(game="2767030",text="season 11.5 nerfed Deadpool",date="2026-12-15")
        s=dict(game=b["game"],text="版本11.5 削弱死侍",t=START+50000)
        self.assertEqual(classify(b,s),"待人工核实同事件")
        for change in (dict(text="版本11.6 削弱死侍"),dict(t=START-1),dict(text="版本11.5 加强死侍"),dict(game="1203220")):
            self.assertNotEqual(classify(b,dict(s,**change)),"待人工核实同事件")

    def test_block_duplicates(self):
        self.assertIsNone(long_key('g','meh'))
        body="playing with friends is fun! "*8
        db=Mock()
        db.execute.return_value.fetchall.return_value=[(.99,'with friends','https://steamcommunity.com/a',START,body.upper()),(.67,'with friends','https://steamcommunity.com/b',START,'with friends')]
        self.assertEqual(search(db,dict(game='2767030',text=body),[1])['rank'],2)

    def test_replay(self):
        rows=[(str(i),'1203220',START+86400*i-30,'en','test','') for i in range(1,8)]
        result=replay(rows)['1203220']
        self.assertEqual((result['unique'],result['overlap'],result['fresh']),(7,6,6))

    def test_sparse(self):
        v=unit('playing friends',{x:1 for x in features('playing friends')})
        self.assertAlmostEqual(sum(n*n for n in v.values()),1)
        self.assertEqual(unit('x',{}),{})
