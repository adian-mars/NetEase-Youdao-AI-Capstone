from unittest import TestCase
from unittest.mock import patch
import tempfile,os
from pathlib import Path
from fastapi import HTTPException
from pulse_metrics import measure,bm25,hybrid
from sky_import import parse,stage
from experiments import retrieval,agents
from backup_desk import backup
from engine import connect
from contextlib import closing
import desk

class MetricTests(TestCase):
    def test_dedupe_multi_boundary(self):
        s=measure([(0,"steam","en","crash crash lag"),(86400,"sky","en","lag"),
           (86401,"sky","en","twitch.tv/test lag"),(172800,"steam","en","lag")],0,2,desk.RULES)
        self.assertEqual((s["total"],s["matched"],s["excluded"]),(2,2,1))
        self.assertEqual(s["topics"][0]["series"],[1,1])
        self.assertEqual(len(s["topics"]),2)

    def test_hybrid(self):
        a,b=bm25("crash",["crash","fun"])
        self.assertGreater(a,b)
        rows={str(i):("r","crash "+str(i%7),i,"",[1,0]) for i in range(9)}
        ids=hybrid("游戏崩溃",rows)
        self.assertEqual(len(set(rows[i][1] for i in ids)),6)
        self.assertEqual(ids,hybrid("游戏崩溃",rows))

    def test_import(self):
        x=dict(uri="at://did:plc:abc/app.bsky.feed.post/aa",record=dict(text="Naraka: Bladepoint crashing",createdAt="2026-12-15T01:00:00Z"))
        batch,n=parse(dict(posts=[x,x]),"1203220")
        self.assertEqual((len(batch),n),(1,0))
        with closing(connect(":memory:")) as db:
            self.assertEqual(stage(db,"1203220",batch),1)
            self.assertEqual(stage(db,"1203220",batch,True),1)
            self.assertEqual(stage(db,"1203220",batch),0)
        self.assertEqual(parse(dict(posts=[x]),"2767030")[1],1)

    def test_experiments(self):
        self.assertEqual(retrieval([dict(id="a",reviewed=True,relevant=["x","y"],rankings={"bm25":["z","y"]})])["bm25"]["mrr_at_k"],.5)
        with self.assertRaises(ValueError):
            agents([dict(id="a",reviewed=True,arms={})])
        item=dict(supported=True,accepted=False,tokens=40)
        self.assertEqual(agents([dict(id="a",reviewed=True,arms=dict(single=item,without_critic=item,full=item))])["full"]["accepted"],0)

    def test_quota_backup(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(desk,"STORE",Path(tmp)/"data.db"),patch.dict(os.environ,GP_DAILY_CALLS="5"):
            desk.reserve(5)
            with self.assertRaises(HTTPException):
                desk.reserve(5)
            dest=Path(tmp)/"backup.db"
            backup(desk.STORE,dest)
            with self.assertRaises(FileExistsError):
                backup(desk.STORE,dest)
