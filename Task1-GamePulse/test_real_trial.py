from unittest import TestCase
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
from real_trial import execute,pilot,batch,review_cached
from tempfile import TemporaryDirectory
from pathlib import Path


class RealTrialTests(TestCase):
    def test_batch_confirmation_and_cache(self):
        ev={"P1":{"text":"demo"}}
        refs={"P1":["pid","rev"]}
        draft=dict(title="集中抱怨",angle="Ask",risk="Unknown",audience="Players",attempts=1,
                   claims=[dict(id="P1",kind="player",quote="demo",text="Feedback")])
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), \
                patch("real_trial.pilot",return_value=(ev,refs)), \
                patch("real_trial.execute",return_value=(draft,[])) as generate, \
                patch("real_trial.read_key",return_value=True) as key, \
                patch("builtins.input",side_effect=["n","y"]) as confirm:
            batch(None,Path(folder))
            confirm.assert_not_called()
            batch(None,Path(folder),True)
            key.assert_not_called()
            generate.assert_not_called()
            batch(None,Path(folder),True)
            batch(None,Path(folder),True)
            generate.assert_called_once()
            self.assertEqual(confirm.call_count,2)
            self.assertEqual(len(list(Path(folder).glob("trial*.json"))),1)
        record=dict(refs=refs,draft=draft)
        self.assertTrue(review_cached(record,ev,refs))
        with self.assertRaises(ValueError):
            review_cached(record,ev,{})
        with self.assertRaises(ValueError):
            review_cached(record,{"P1":{"text":"changed"}},refs)

    def test_balance_is_players_only(self):
        from unittest.mock import MagicMock
        from real_trial import CASES
        db=MagicMock()
        db.execute.return_value.fetchall.return_value=[
            (str(i),"v",s) for i,s in enumerate(CASES["balance"][3])]
        ev,_=pilot(db,case="balance")
        db.execute.assert_called_once()
        self.assertEqual(set(ev),{"P1","P2","P3"})
        self.assertEqual(db.execute.call_args.args[1][0],"2767030")

    def test_block_invented_event(self):
        with patch("real_trial.run",return_value={"claims":[{"kind":"player"}],
                                                "title":"Steam历史测试"}) as run,redirect_stdout(StringIO()):
            with self.assertRaisesRegex(ValueError,"Unsupported test event"):
                execute({"P1":{"text":"demo"}},case="balance")

    def test_players_only_preserves_sample(self):
        from unittest.mock import MagicMock
        db=MagicMock()
        rows=[("1","v","优化太烂"),("2","v","优化真差"),("3","v","优化太差了")]
        db.execute.return_value.fetchall.side_effect=[rows,rows,[("doc","维护")]]
        ev,refs=pilot(db,players_only=True)
        db.execute.assert_called_once()
        full,mapping=pilot(db)
        self.assertEqual(full.pop("O1"),{"text":"维护"})
        self.assertEqual(mapping.pop("O1"),"doc")
        self.assertEqual((ev,refs),(full,mapping))
        self.assertEqual(set(ev),{"P1","P2","P3"})

    def test_block_changed_sample(self):
        from unittest.mock import MagicMock
        db=MagicMock()
        db.execute.return_value.fetchall.return_value=[("1","v","other")]
        with self.assertRaises(ValueError):
            pilot(db)

    def test_no_api(self):
        answers=iter([{},dict(title="Test",angle="Ask",audience="Players",risk="Unknown",
                              claims=[dict(id="P1",text="Player feedback")]),{"pass":True}])
        def mock(prompt,data,usage_callback):
            usage_callback({"total_tokens":10})
            return next(answers)
        with patch("real_trial.llm",mock),redirect_stdout(StringIO()):
            result,usage=execute({"P1":{"text":"demo"}})
        self.assertEqual(result["attempts"],1)
        self.assertEqual(sum(x["total_tokens"] for x in usage),30)
