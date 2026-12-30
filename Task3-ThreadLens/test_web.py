"""Local end-to-end HTTP test using artificial search results and model responses."""
import http.client
import threading
import json
from unittest.mock import patch
import online
from server import create
calls=[]
def model(data,key,system):
    calls.append((system, data.copy()))
    if system==online.PLAN:
        return {"query":"电网公告 时间"},38
    if system==online.REVIEW:
        return {"ok":True,"segments":["1.1"]},12
    return {"msg":"公告仅说明时间。","verdict":"证据不足","refs":refs},90

def lookup(query,key):
    calls.append(("search",query))
    return results

row=dict(title="测试公告",url="https://source.example/news",summary="这份模拟公告只记录了事发时间，没有说明原因。",
         rerank_score=2.5,date="2025-04-28T12:00:00Z")
results=[row,dict(row,url="javascript:alert(1)"),dict(row,url="https://other.example/",date="2099-01-01T00:00:00Z"),
         dict(row,url="https://third.example",rerank_score=0.9),dict(row,url="https://source.example/duplicate"),
         dict(row,url="https://third.example/duplicate"),dict(row,url="https://second.example",date=None,summary="另外一条不同的公告，说明了具体的停电范围。")]
refs=[1]
base=dict(post="有消息称输电线起火导致停电",q="@grok 这是真的吗？",history=[],paid=True)
def unavailable(url,key):
    raise online.Invalid("正文不足")
with create("dummy",model,lookup,unavailable) as app:
    threading.Thread(target=app.serve_forever,daemon=True).start()
    def send(data,origin=None):
        conn=http.client.HTTPConnection(app.host,timeout=5)
        conn.request("POST","/web",json.dumps(data),{"Origin":origin or "http://"+app.host,"Content-Type":"application/json"})
        res=conn.getresponse()
        payload=res.read().decode()
        conn.close()
        assert "dummy" not in payload
        return res.status,json.loads(payload)
    assert send(base,"https://example.org")[0]==403
    for invalid in [dict(paid=False),dict(q="无提及"),dict(q="@grokabc"),dict(post="这是测试 test@example.org"),dict(post="短")]:
        assert send(dict(base,**invalid))[0]==422
    assert not calls
    code,out=send(base)
    assert code==200 and out["kept"]==2 and out["sources"][0]["url"]==row["url"] and out["tokens"]==140
    assert len(calls)==4 and "url" not in calls[-2][1]["evidence"][1]
    follow=dict(base,q="哪份公告？",history=[dict(q=base["q"],msg=out["msg"])])
    assert send(follow)[0]==200 and calls[-4][1]["branch"]==follow["history"]
    for refs in [[3],[-1],[True],["1"]]:
        assert send(base)[0]==422
    refs=[]
    assert send(base)[1]["sources"]==[]
    results=[]
    assert send(base)[1]["models"]==1 and calls[-1][0]=="search"
    app.shutdown()
with patch("online.http.client.HTTPSConnection") as client:
    res=client.return_value.getresponse.return_value
    res.status=200
    res.read.return_value=json.dumps({"results":[row]}).encode()
    assert online.search("test","dummy")==[row]
    assert client.return_value.request.call_args.args[1]=="/v1/tools/search"
    for status in [401,402,403,429,500]:
        res.status=status
        try:
            online.search("test","dummy")
            raise AssertionError()
        except online.Invalid as exc:
            assert str(status) in str(exc)
print("PASS web HTTP: gating, search, filtering, grounding IDs, branch, no results, API errors")
