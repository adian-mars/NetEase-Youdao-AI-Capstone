import unittest,json,zipfile,tempfile
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone
import online,compare
from server import Problem

FACT="The expert panel found oscillations and voltage control gaps triggered cascading disconnections."
LONG=("General navigation and introductory material. "*65)+"\n"+FACT
ROW=dict(url="https://www.source.example/doc#1",title="测试材料",summary="这份测试材料来自模拟搜索，用于验证失败处理。",rerank_score=2.2,authority=4)
REQ=dict(post="某地区发生停电事故。",q="@grok 原因是什么？",history=[],paid=True)
def reader(url,key):
    return LONG
def model(ctx,key,prompt):
    if prompt==online.PLAN:
        return {"query":"电网 原因","terms":["oscillations","voltage"]},10
    if prompt==online.WRITE:
        return {"verdict":"有依据","msg":"模拟回答，振荡与电压控制问题引发连锁脱网。","refs":[1]},15
    return {"ok":True,"segments":[next((k for k,v in ctx["segments"].items() if FACT in v),"0.1")]},20
def execute(req=REQ,key="dummy",*args,fn=model,rd=reader):
    return online.check(req,key,fn,lambda q,k:[ROW],Problem,rd)

class Tests(unittest.TestCase):
    def test_passage(self):
        self.assertNotIn(FACT,LONG[:500])
        self.assertIn(FACT,online.passage(LONG,["voltage"]))
        self.assertLessEqual(len(online.passage(LONG,["voltage"])),1450)
    def test_fetch_schema(self):
        with patch("online.http.client.HTTPSConnection") as c:
            res=c.return_value.getresponse.return_value
            res.status=200
            res.read.return_value=json.dumps({"content":LONG}).encode()
            self.assertEqual(online.fetch(ROW["url"],"dummy"),LONG)
            self.assertEqual(c.return_value.request.call_args.args[1],"/v1/tools/fetch")
            res.status=403
            with self.assertRaises(online.Invalid):
                online.fetch(ROW["url"],"dummy")
    def test_rank(self):
        b=dict(ROW,authority=0,url="https://news.example/",summary="来自其他站点的不同内容，模拟第二篇媒体转载。",rerank_score=2.3)
        self.assertEqual(online.candidates([b,ROW],datetime.now(timezone.utc))[0]["authority"],4)
    def test_audit_codes(self):
        segments={"1.1":"first","2.1":"second"}
        for response,code in [
            ({"ok":False,"reason":"off_topic"},"model_off_topic"),
            ({"ok":True,"segments":["1.9"]},"unknown_segment"),
            ({"ok":True,"segments":["1.1","1.1"]},"missing_side"),
            ({"ok":True,"segments":["1.1","2.1"]},"accepted")]:
            self.assertEqual(online.validate_review(response,segments,"存在分歧")[1],code)
    def test_metrics(self):
        r=execute()
        self.assertEqual(r["models"],3)
        self.assertEqual(r["tokens"],45)
        self.assertEqual(r["sources"][0]["kind"],"网页正文")
        self.assertIn("证据审查",r["timings"])
        self.assertEqual(r["sources"][0]["quote"],FACT)
    def test_reject(self):
        for proof in [[],[{"id":1,"quote":"完全虚构无法在原文找到的句子"}],[{"id":2,"quote":FACT}]]:
            def wrong(ctx,key,prompt):
                return ({"ok":True,"segments":proof},20) if prompt==online.REVIEW else model(ctx,key,prompt)
            r=execute(fn=wrong)
            self.assertFalse(r["sources"])
            self.assertEqual(r["review"],"未通过")
            self.assertNotIn("模拟回答",r["msg"])
    def test_review_failure(self):
        def fail(ctx,key,prompt):
            if prompt==online.REVIEW:
                raise Problem("timeout")
            return model(ctx,key,prompt)
        self.assertEqual(execute(fn=fail)["review"],"审查未完成")
    def test_fallback(self):
        def fail(url,key):
            raise online.Invalid("HTTP 403")
        r=execute(rd=fail)
        self.assertEqual(r["candidates"][0]["kind"],"搜索摘要")
        self.assertEqual(r["review"],"未通过")
    def test_compare(self):
        turns=[]
        def run(req,*args):
            turns.append(len(req["history"]))
            return execute(req)
        rows=list(compare.run("dummy",run))[-1]
        self.assertEqual(turns,[0,1,0])
        self.assertEqual(sum(x["v1.3"]["tokens"] for x in rows),5492)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"test.zip"
            compare.save(rows,path)
            with zipfile.ZipFile(path) as z:
                self.assertEqual(len(json.loads(z.read("results.json"))),3)
                self.assertNotIn("dummy",z.read("comparison.html").decode())
                self.assertIsNone(z.testzip())
if __name__=="__main__":
    unittest.main(verbosity=2)
