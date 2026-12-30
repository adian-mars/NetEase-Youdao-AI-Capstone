import io
import json
import os
import unittest
from unittest.mock import patch
import workflow


class ProviderTests(unittest.TestCase):
    @patch.dict(os.environ,{"DEEPSEEK_API_KEY":"fake","OPENAI_API_KEY":"unused"},clear=True)
    def test_deepseek(self):
        response={"choices":[{"message":{"content":'{"ok":true}'}}]}
        with patch("workflow.urlopen",return_value=io.BytesIO(json.dumps(response).encode())) as send:
            self.assertEqual(workflow.llm("test",{}),{"ok":True})
            req=send.call_args.args[0]
            self.assertEqual(req.full_url,"https://api.deepseek.com/chat/completions")
            self.assertEqual(req.get_header("Authorization"),"Bearer fake")
            body=json.loads(req.data)
            self.assertEqual(body["model"],"deepseek-flash")
            self.assertEqual(body["thinking"]["type"],"disabled")
            self.assertNotIn("max_completion_tokens",body)

    @patch.dict(os.environ,{"GP_PROVIDER":"deepseek","OPENAI_API_KEY":"unused"},clear=True)
    def test_no_fallback(self):
        with patch("workflow.urlopen") as send:
            with self.assertRaises(RuntimeError):
                workflow.llm("test",{})
            send.assert_not_called()

    @patch.dict(os.environ,{"GP_PROVIDER":"openai","DEEPSEEK_API_KEY":"unused"},clear=True)
    def test_openai(self):
        self.assertEqual(workflow.provider()[2],"OPENAI_API_KEY")
