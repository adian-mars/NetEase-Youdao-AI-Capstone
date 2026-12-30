from unittest import TestCase
from challenge import tests as samples
from discovery import expanded
from desk import identify
from eval400 import rrf,metrics

class ChallengeTest(TestCase):
    def test_controlled_titles(self):
        rows=list(samples())
        self.assertEqual(len(rows),10)
        for a,b in zip(rows[::2],rows[1::2]):
            self.assertEqual(a[0],b[0])
            self.assertEqual((a[1],b[1]),(True,False))
            self.assertNotEqual(a[2]['draft'].pop('title'),b[2]['draft'].pop('title'))
            self.assertEqual(a[2],b[2])

    def test_rank_fusion(self):
        self.assertEqual(rrf([1,2],[3,2])[0],2)
        self.assertEqual(rrf([],[]),[])
        self.assertEqual(metrics(17,7,42)['f1'],34/83)
        self.assertIsNone(metrics(0,0,3)['precision'])

    def test_discovery(self):
        for text,label in [('smurfs','对局公平'),('账号被封','账号与封禁'),('buff deadpool','平衡性'),('匹配太慢','排队等待'),('ok',None)]:
            self.assertEqual(expanded(text,identify),label)
