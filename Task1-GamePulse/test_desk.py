from unittest import TestCase
from unittest.mock import patch,MagicMock
from tempfile import TemporaryDirectory
from pathlib import Path
from fastapi.testclient import TestClient
import desk
from engine import digest,pack

class DeskTests(TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(desk,"STORE",Path(folder.name)/"test.db"))
        self.enterContext(patch.object(desk,"PG",return_value=MagicMock()))
        self.enterContext(patch.object(desk,"local_uri",return_value="test"))
        self.enterContext(patch.object(desk,"read_key",return_value="fake"))
        ev={"P1":{"text":"demo"}}
        refs={"P1":["one","rev"]}
        self.key=digest(pack([ev,refs]))
        self.enterContext(patch.object(desk,"candidates",side_effect=lambda db,days:[
            dict(id=self.key,ev=ev,refs=refs,mode="仅评论",game="漫威争锋",topic="社区氛围")]))
        draft=dict(title="标题",angle="角度",risk="风险",audience="玩家",
                   claims=[dict(id="P1",text="反馈",quote="demo",kind="player")])
        self.generate=self.enterContext(patch.object(desk,"execute",return_value=(draft,[])))
        self.client=TestClient(desk.app)
        self.headers={"X-Token":desk.TOKEN}
        self.payload={"ids":[self.key],"confirmed":True}

    def test_permissions(self):
        self.assertIn(desk.TOKEN,self.client.get("/").text)
        self.assertEqual(self.client.post("/generate",json=self.payload).status_code,403)
        for body in [dict(ids=[self.key],confirmed=False),dict(ids=[self.key]*4,confirmed=True)]:
            self.assertEqual(self.client.post("/generate",json=body,headers=self.headers).status_code,422)
        self.generate.assert_not_called()

    def test_generation_review_export(self):
        for _ in range(2):
            self.assertEqual(self.client.post("/generate",json=self.payload,headers=self.headers).status_code,200)
        self.generate.assert_called_once()
        url="/export/"+self.key
        self.assertEqual(self.client.get(url).status_code,409)
        for i,status in enumerate(["待修改","已驳回","已采纳"]):
            data=dict(title="新标题",angle="新角度",status=status,version=i,note="复核")
            for code in (200,409):
                self.assertEqual(self.client.post("/review/"+self.key,json=data,headers=self.headers).status_code,code)
            self.assertEqual(self.client.get(url).status_code,200 if i==2 else 409)
        result=self.client.get(url).json()
        self.assertEqual(result["title"],"新标题")
        self.assertEqual(result["draft"]["title"],"标题")
        self.assertEqual(len(result["history"]),3)
        self.assertNotIn("refs",result)

    def test_topic_filter(self):
        self.assertIsNone(desk.identify("维护和新技能"))
        self.assertEqual(desk.identify("balancing is horrible"),"平衡性")
        self.assertEqual(desk.identify("插帧优化"),"性能优化")
