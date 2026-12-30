from unittest import TestCase
from unittest.mock import patch
from engine import connect,analyze,ingest
from main import seed,DEMO_END
from gpu_bridge import encode


class Isolation(TestCase):
    def setUp(self):
        self.db=connect(":memory:")
        seed(self.db)
        self.addCleanup(self.db.close)

    def test_models_coexist(self):
        before=self.db.execute("select * from parts order by pid,seq").fetchall()
        with patch("gpu_bridge.encode",side_effect=lambda texts:[[1.]+[0.]*1023 for t in texts]):
            analyze(self.db,"2767030",DEMO_END,"bge")
            analyze(self.db,"2767030",DEMO_END,"bge")
        self.assertEqual(before,self.db.execute("select * from parts order by pid,seq").fetchall())
        self.assertEqual(34,self.db.execute("select count(*) from bge_parts").fetchone()[0])
        ingest(self.db,"2767030","sky",("0",DEMO_END-32400,DEMO_END,"zh","changed","x"))
        self.assertEqual(33,self.db.execute("select count(*) from bge_parts").fetchone()[0])

    @patch("gpu_bridge.Path.is_file",return_value=True)
    @patch("gpu_bridge.worker",return_value=[[0.]*1024])
    def test_invalid_norm(self,*_):
        with self.assertRaises(ValueError):
            encode(["test"])
