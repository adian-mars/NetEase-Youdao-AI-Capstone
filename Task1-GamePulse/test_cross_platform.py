import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock,patch
from cross_platform import samples,period,search,draft,report

class CrossPlatform(TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file=Path(folder.name)/"sample.json"
        self.row=dict(game="1203220",date="2026-12-11",url="https://backloggd.com/u/test/review/123/",
                      text="感到失望。",note="不计入上手难度。")
        self.db=Mock()
        self.db.execute.return_value.fetchall.return_value=[(.75,"对新手并不友好","https://steamcommunity.com/test",1797144735,'对新手并不友好')]

    def test_commentary_excluded(self):
        self.file.write_text(json.dumps([self.row,self.row]))
        [r]=samples([self.file])
        self.assertNotIn("note",r)
        self.assertIsNone(search(self.db,r,[]))

    def test_dates(self):
        self.assertEqual([period("2026-12-"+x) for x in ("09","10","11","17","18")],
                         ["跨期","边界日待核","周内","边界日待核","跨期"])

    def test_invalid_url(self):
        self.file.write_text(json.dumps([dict(self.row,url="https://backloggd.com.example.org/u/a/review/1/")]))
        with self.assertRaises(ValueError):
            samples([self.file])

    @patch("workflow.llm",side_effect=AssertionError("paid call"))
    def test_pipeline(self,_):
        r=dict(self.row,text="skill floor <script>",kind="列表摘录")
        r["match"]=search(self.db,r,[])
        r["agent"]=draft(r)
        self.assertEqual([x[0] for x in r["agent"]["stages"]],["Insight","Strategy","Evidence","Critic"])
        self.assertNotIn("<script>",report([r]))
        self.assertEqual(len(r["agent"]["result"]["claims"]),2)
