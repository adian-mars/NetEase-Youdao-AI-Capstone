from unittest import TestCase
from cluster_audit import label
from pair_sweep import metrics


class AuditChecks(TestCase):
    def test_generic(self):
        self.assertEqual(label(["Good game","buen juego","好玩"]), "泛评价")
        self.assertEqual(label(["Yes","NO.","yeah"]), "泛评价")

    def test_concrete(self):
        for text,expected in [("balancing is horrible","游戏平衡"),
                              ("toxic community","社区氛围"),
                              ("overwatch with marvel","竞品对比"),
                              ("matchmaking is bad","对局公平"),
                              ("优化太差了","性能优化反馈")]:
            self.assertEqual(label([text]),expected)

    def test_ambiguous(self):
        self.assertEqual(label([]),"待人工复核")
        self.assertEqual(label(["good game","toxic community"]),"待人工复核")

    def test_scores(self):
        m=metrics([(True,True),(False,True),(True,False)],lambda r:r[1])
        self.assertEqual(m["f1"],.5)
        self.assertIsNone(metrics([],lambda r:False)["f1"])
