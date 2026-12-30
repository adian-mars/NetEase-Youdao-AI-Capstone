"""Check host Docker and GPU. Optional single synthetic DeepSeek request."""
import getpass
import os
import subprocess
import sys
from urllib.error import HTTPError, URLError


def probe():
    for args in (["docker","version","--format","{{.Server.Version}}"],
                 ["nvidia-smi","--query-gpu=name,memory.free","--format=csv"]):
        try:
            subprocess.run(args,timeout=15,check=True)
        except (OSError,subprocess.SubprocessError):
            print(args[0],"unavailable")
    try:
        import torch
        print("torch",torch.__version__,"CUDA",torch.cuda.is_available())
        if torch.cuda.is_available():
            print("GPU tensor check",torch.ones(2,device="cuda").sum().item())
    except (ImportError,RuntimeError,OSError) as exc:
        print("GPU runtime unavailable:",type(exc).__name__)


def smoke():
    import json
    from urllib.request import Request,urlopen
    from workflow import provider
    os.environ.update(GP_PROVIDER="deepseek",GP_MODEL="deepseek-flash")
    _,url,_,model=provider()
    if not sys.stdin.isatty():
        raise SystemExit("Interactive terminal required")
    key=getpass.getpass("DeepSeek API key (hidden, one paid test, Enter cancels): ").strip()
    if not key:
        return
    req=Request(url,data=json.dumps(dict(model=model,thinking={"type":"disabled"},max_tokens=32,
        response_format={"type":"json_object"},messages=[{"role":"user","content":'Return only JSON {"ok":true}'}])).encode(),
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    try:
        with urlopen(req,timeout=30) as resp:
            data=json.load(resp)
        print("DeepSeek JSON:",json.loads(data["choices"][0]["message"]["content"])=={"ok":True},
              "tokens:",data.get("usage",{}).get("total_tokens"))
    except HTTPError as e:
        print("HTTP",e.code)
    except (URLError,OSError,ValueError,KeyError,IndexError,TypeError):
        print("Request or JSON validation failed")


if __name__=="__main__":
    probe()
    if "--deepseek" in sys.argv:
        smoke()
