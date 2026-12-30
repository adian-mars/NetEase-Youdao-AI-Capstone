"""Download pinned BAAI model files only, checking SHA-256 before use."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib,time,urllib.request as http
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent/"models"/"bge-m3"
REV="5617a9f61b028005a4858fdac845db406aefb181"
BASE="https://huggingface.co/BAAI/bge-m3/resolve/"+REV+"/"
CHUNK=8*1024**2

class ModelHostsOnly(http.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        target=urlsplit(newurl)
        if target.scheme!="https" or target.netloc not in {
            "huggingface.co","us.aws.cdn.hf.co","cas-bridge.xethub.hf.co","cdn-lfs.hf.co",
            "cdn-lfs-us-1.hf.co","cdn-lfs-eu-1.hf.co"}:
            raise PermissionError("Refused redirect outside approved model hosts")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(name,size,sha):
    if name not in ("pytorch_model.bin","tokenizer.json"):
        raise ValueError("Only pinned inference files are permitted")
    path=ROOT/name
    if path.exists() and hashlib.file_digest(path.open("rb"),"sha256").hexdigest()==sha:
        return
    def part(i):
        out=ROOT/(name+"."+str(i)+".part")
        start=i*CHUNK
        end=min(size,start+CHUNK)-1
        if out.exists() and out.stat().st_size==end-start+1:
            return out
        for retry in range(3):
            try:
                req=http.Request(BASE+name,headers={"Range":f"bytes={start}-{end}"})
                with http.build_opener(ModelHostsOnly()).open(req,timeout=90) as r:
                    if r.getheader("Content-Range")!=f"bytes {start}-{end}/{size}":
                        raise ValueError("Invalid range "+str(r.getheader("Content-Range")))
                    data=r.read(CHUNK+1)
                if len(data)!=end-start+1:
                    raise ValueError("Incomplete range")
                out.write_bytes(data)
                return out
            except Exception as e:
                print(i,type(e).__name__,getattr(e,"code",""),flush=True)
                if retry==2:raise
                time.sleep(2**retry)
    part(0)
    print(name,"first chunk OK",flush=True)
    count=(size+CHUNK-1)//CHUNK
    with ThreadPoolExecutor(8) as pool:
        pieces=[]
        for piece in pool.map(part,range(count)):
            pieces.append(piece)
            if len(pieces)%20==0:
                print(name,len(pieces),"/",count,flush=True)
    tmp=path.with_suffix(".joining")
    digest=hashlib.sha256()
    with tmp.open("wb") as f:
        for piece in pieces:
            data=piece.read_bytes()
            digest.update(data)
            f.write(data)
    if digest.hexdigest()!=sha:raise ValueError("checksum mismatch")
    tmp.replace(path)
    for piece in pieces:piece.unlink()
    print(name,"verified",flush=True)

if __name__=="__main__":
    ROOT.mkdir(exist_ok=True,parents=True)
    fetch("tokenizer.json",17098108,"21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08")
    fetch("pytorch_model.bin",2271145830,"b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38")
