"""Offline dense XLM-R encoder for the pinned BGE-M3 checkpoint. No HTTP client."""
import sys,json,hashlib
from pathlib import Path

def local_only(event,args):
    if event in {"socket.connect","socket.getaddrinfo","socket.sendto",
                 "socket.gethostbyname","urllib.Request","subprocess.Popen","os.system"}:
        raise PermissionError("GPU worker does not require network or child processes")

if __name__=="__main__":
    sys.addaudithook(local_only)

import torch
import torch.nn.functional as F


def verify(file,sha):
    with file.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=sha:
            raise ValueError("Unexpected file hash: "+file.name)


def baseline(rows):
    v=torch.tensor(rows,device="cuda",dtype=torch.float32)
    dots=v@v.T
    ref=v[:32].cpu()@v[:32].cpu().T
    delta=(dots[:32,:32].cpu()-ref).abs().max().item()
    if not torch.isfinite(dots).all() or delta>1e-4:
        raise ValueError("Matrix validation failed")
    return dict(device=torch.cuda.get_device_name(),torch=torch.__version__,shape=list(v.shape),
                pairs=dots.numel(),max_error_32=delta)


def forward(w,ids,mask):
    def norm(x,key):
        return F.layer_norm(x,(x.size(-1),),w[key+".weight"],w[key+".bias"],1e-5)
    def linear(x,key):
        return F.linear(x,w[key+".weight"],w[key+".bias"])
    p="embeddings."
    pos=mask.long().cumsum(1)*mask+1
    x=w[p+"word_embeddings.weight"][ids]+w[p+"token_type_embeddings.weight"][0]
    x=norm(x+w[p+"position_embeddings.weight"][pos],p+"LayerNorm")
    b,s,_=x.shape
    for i in range(24):
        prefix=f"encoder.layer.{i}."
        a=prefix+"attention."
        q,k,v=[linear(x,a+"self."+part).view(b,s,16,64).transpose(1,2) for part in ("query","key","value")]
        y=F.scaled_dot_product_attention(q,k,v,attn_mask=mask[:,None,None,:])
        y=y.transpose(1,2).reshape(b,s,1024)
        x=norm(x+linear(y,a+"output.dense"),a+"output.LayerNorm")
        y=F.gelu(linear(x,prefix+"intermediate.dense"))
        x=norm(x+linear(y,prefix+"output.dense"),prefix+"output.LayerNorm")
    return F.normalize(x[:,0].float(),dim=-1)


def encode(root,texts,device="cuda"):
    from tokenizers import Tokenizer
    path=root/"pytorch_model.bin"
    verify(path,"b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38")
    verify(root/"tokenizer.json","21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08")
    tokenizer=Tokenizer.from_file(str(root/"tokenizer.json"))
    tokenizer.enable_truncation(max_length=512)
    tokenizer.enable_padding(pad_id=1,pad_token="<pad>")
    weights=torch.load(path,map_location="cpu",weights_only=True)
    dtype=torch.float32 if device=="cpu" else torch.float16
    w={k.removeprefix("roberta."):v.to(device,dtype=dtype) for k,v in weights.items()}
    out=[None]*len(texts)
    order=sorted(range(len(texts)),key=lambda i:len(texts[i]))
    for start in range(0,len(order),4):
        group=order[start:start+4]
        enc=tokenizer.encode_batch([texts[i] for i in group])
        ids=torch.tensor([x.ids for x in enc],device=device)
        mask=torch.tensor([x.attention_mask for x in enc],device=device,dtype=torch.bool)
        for i,row in zip(group,forward(w,ids,mask).tolist(),strict=True):
            out[i]=row
    return out


if __name__=="__main__":
    payload=json.load(sys.stdin.buffer)
    with torch.inference_mode():
        answer=baseline(payload["baseline"]) if "baseline" in payload else encode(Path(payload["root"]),payload["texts"],"cpu" if payload.get("cpu") else "cuda")
    print(json.dumps(answer,allow_nan=False))
