import io
import os
import json
import unittest
from unittest.mock import patch
from graph import run
from workflow import llm


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.ev={"P1":{"text":"Long queue."},"O1":{"text":"Maintenance."}}
        self.draft=dict(title="Feedback",angle="Ask",risk="Unknown",audience="Players",
                        claims=[dict(id="P1",text="Player reports a long queue")])

    def simulate(self,replies):
        history=[]
        def fake(prompt,data):
            history.append(prompt)
            value=replies.pop(0)
            if isinstance(value,Exception):
                raise value
            return value
        result=run(self.ev,fake)
        self.assertLessEqual(len(history),5)
        self.assertFalse(replies)
        return result

    def test_critic_only_retry(self):
        out=self.simulate([{},self.draft,{"pass":"true"},{"pass":True}])
        self.assertEqual(out["claims"][0]["quote"],"Long queue.")
        self.assertEqual(out["attempts"],2)

    def test_rejection_diagnostic(self):
        with self.assertRaisesRegex(ValueError,"Critic rejected: no support"):
            self.simulate([{},self.draft,{"pass":False},self.draft,{"pass":False,"reason":"no support"}])

    def test_json_diagnostic(self):
        with self.assertRaisesRegex(ValueError,"Strategy JSON: truncated"):
            self.simulate([{},ValueError("broken"),ValueError("truncated")])

    def test_fabricated_quote(self):
        self.draft["claims"][0]["quote"]="fabrication"
        with self.assertRaisesRegex(ValueError,"Evidence: .*quote not found"):
            self.simulate([{},self.draft,self.draft])

    def test_insight_diagnostic(self):
        with self.assertRaisesRegex(ValueError,"Insight: empty"):
            self.simulate([ValueError("empty")])

    @patch.dict(os.environ,{"GP_PROVIDER":"deepseek","DEEPSEEK_API_KEY":"fake"},clear=True)
    def test_length(self):
        with patch("workflow.urlopen",return_value=io.BytesIO(json.dumps({"choices":[{"finish_reason":"length"}]}).encode())):
            with self.assertRaisesRegex(ValueError,"truncated"):
                llm("demo",{})
