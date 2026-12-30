from unittest import TestCase
from unittest.mock import patch
from paired import compare,blind,grade
from pulse_metrics import history
import mobile_labels as ml
import json

class DeliveryTests(TestCase):
    def test_trial(self):
        answers=iter([dict(needs='n'),dict(title="选题",angle="角度",risk="风险",audience="用户",claims=[dict(id="P1",text="观点")]),{"pass":True},dict(title="选题",angle="角度",risk="风险",audience="用户",claims=[dict(id="P1",text="观点")])])
        def mock(prompt,data,usage_callback):
            usage_callback({"total_tokens":10})
            return next(answers)
        ev={"P1":{"text":"demo"}}
        arms=compare("游戏",ev,mock)
        self.assertEqual([arms[k]["tokens"] for k in ("single","without_critic","full")],[10,20,30])
        cards,mapping=blind([dict(id="x",arms=arms,ev=ev,game="游戏")])
        self.assertEqual(len(cards),3)
        merged,links=blind([dict(id="x",arms=arms,ev=ev,game="游戏")],merge=True)
        self.assertEqual(len(merged),1)
        res=grade(links,{merged[0]['code']:dict(accepted=True,supported=True)})
        self.assertEqual([res[k]["tokens"] for k in ("single","without_critic","full")],[10,20,30])
        with self.assertRaises(ValueError):
            grade(mapping,{})
        self.assertEqual(grade(mapping,{k:dict(accepted=False,supported=True) for k in mapping})["full"]["supported"],1)

    def test_phase(self):
        self.assertEqual(history([4,9,16,3],[True,True,True,False]),['覆盖不足','上升待确认','上升','覆盖不足'])

    def test_invalid(self):
        data=[(1,'v','1203220','@abc text https://example.com','english')]
        obj=ml.bundle(data,'dev')
        self.assertNotIn('@abc',obj['items'][0]['text'])
        obj["answers"]=[dict(n=1,rev="invalid",state="单一话题",need="",event="",mood="未知")]
        with patch.object(ml,'rows',return_value=data):
            with self.assertRaises(ValueError):
                ml.receive(None,obj)
