from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import live_expanded as live
from expanded_batch import ALL,NEW
from cross_platform import draft,topics,dump

class Expanded(TestCase):
    def test_separate_rules(self):
        for k,t in zip(NEW,["balancing","matchmaking","stuttering","toxic","monetization"]):
            self.assertIn(k,topics(t,ALL))
            self.assertNotIn(k,topics(t))

    def test_dual(self):
        r=dict(text="很不平衡",kind="摘录",date="2026-12-15",game="2767030",match=dict(topic="平衡性",text="unbalanced"))
        a=draft(r,rules=ALL)
        self.assertEqual({x['id'] for x in a['result']['claims']},{'P1','P2'})
        r['text']='无关'
        with self.assertRaises(ValueError):draft(r,rules=ALL)

    def test_resume(self):
        with TemporaryDirectory() as d:
            r=dict(index=44,text="不平衡",kind="摘录",date="2026-12-15",game="2767030",match=dict(topic="平衡性",text="unbalanced"))
            dump(Path(d)/'Expanded_pairs.json',[r])
            with patch.object(live,'ROOT',Path(d)),patch.object(live,'CASES',[(44,'平衡性')]),patch.object(live,'EXPECTED',{44:live.signature(r)}),patch.object(live,'saved',return_value=True),patch.object(live,'provider',return_value=('deepseek',)),patch.object(live,'draft',return_value=draft(r,rules=ALL)) as call:
                live.run_batch()
                live.run_batch()
                self.assertEqual(call.call_count,1)
                r['text']='改动'
                dump(Path(d)/'Expanded_pairs.json',[r])
                with self.assertRaises(SystemExit):live.run_batch()
                self.assertEqual(call.call_count,1)
