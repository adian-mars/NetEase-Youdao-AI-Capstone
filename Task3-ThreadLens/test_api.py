import json,threading,http.client
from unittest.mock import patch
from server import create,provider,Problem,ask
from local_key import read_key
calls=[]
def fake(data,key):
    calls.append(data)
    return dict(topic="all",kind="answer",msg="首日只确认停电。",refs=[1]),123
req=dict(id=0,date="2025-04-28",q="@grok 这是真的吗？",prev="")
with create("dummy",fake) as app:
    threading.Thread(target=app.serve_forever,daemon=True).start()
    def send(path,body=None,origin=None):
        conn=http.client.HTTPConnection(app.host,timeout=5)
        conn.request("GET" if body is None else "POST",path,json.dumps(body) if body else None,
                     {"Origin":origin or "http://"+app.host,"Content-Type":"application/json"})
        r=conn.getresponse()
        data=r.read().decode()
        conn.close()
        assert "dummy" not in data
        return r.status,data
    assert "DeepSeek Flash" in send("/")[1]
    assert json.loads(send("/status")[1])=={"ready":True}
    assert send("/local_key.py")[0]==404
    assert send("/ask",req,"https://untrusted.invalid")[0]==403
    assert send("/ask",dict(req,q="@grok 查住址"))[0]==422
    assert send("/ask",dict(req,q="是真的吗"))[0]==422
    assert not calls
    code,reply=send("/ask",req)
    assert code==200 and json.loads(reply)["tokens"]==123 and len(calls)==1
    assert len(calls[0]["evidence"])==1
    app.shutdown()
for bad in [[],[2],[True],["1"]]:
    try:
        ask(req,"dummy",lambda d,k:(dict(fake(d,k)[0],refs=bad),1))
        assert False
    except Problem:
        pass
with patch("server.http.client.HTTPSConnection") as client:
    res=client.return_value.getresponse.return_value
    for status in [401,402,429,500]:
        res.status=status
        try:
            provider({},"dummy")
            assert False
        except Problem as e:
            assert str(status) in str(e) and "dummy" not in str(e)
    client.return_value.request.side_effect=TimeoutError()
    try:
        provider({},"dummy")
        assert False
    except Problem:
        pass
print("PASS mock HTTP, origin, key isolation, cutoff, refs, errors and timeout. No paid requests.")
