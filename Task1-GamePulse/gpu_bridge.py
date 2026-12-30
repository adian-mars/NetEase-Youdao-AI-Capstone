"""Use a dedicated local torch environment without modifying the API environment."""
import json,math,os,subprocess,sys
from pathlib import Path
from fetch_bge import ROOT

HERE=Path(__file__).resolve().parent

def offline_environment():
    keep={"SYSTEMROOT","WINDIR","PATH","TEMP","TMP","USERPROFILE","LOCALAPPDATA",
          "APPDATA","PROGRAMFILES","PROGRAMDATA","CUDA_PATH","CUDA_VISIBLE_DEVICES",
          "HOMEDRIVE","HOMEPATH","NUMBER_OF_PROCESSORS","SYSTEMDRIVE","COMSPEC"}
    env={k:v for k,v in os.environ.items() if k.upper() in keep}
    env.update(HF_HUB_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",DO_NOT_TRACK="1",
               TRANSFORMERS_OFFLINE="1",OTEL_SDK_DISABLED="true")
    return env

def worker(payload):
    default=Path.home()/"AppData/Local/Anaconda/envs/bert_env/python.exe"
    python=os.getenv("GP_GPU_PYTHON",str(default) if default.exists() else sys.executable)
    proc=subprocess.run([python,"-I",str(HERE/"local_gpu.py")],input=json.dumps(payload).encode(),
                        stdout=subprocess.PIPE,check=True,timeout=1200,env=offline_environment())
    return json.loads(proc.stdout)


def encode(texts, *, cpu=False):
    if not texts:
        return []
    root=Path(os.getenv("GP_BGE_DIR",str(ROOT))).resolve()
    for f in ("pytorch_model.bin","tokenizer.json"):
        if not (root/f).is_file():
            raise FileNotFoundError(f"BGE-M3 file missing: {root/f}")
    rows=worker(dict(root=str(root),texts=texts,cpu=cpu))
    if len(rows)!=len(texts) or any(len(v)!=1024 or not math.isclose(sum(x*x for x in v),1,abs_tol=.001) for v in rows):
        raise ValueError("Invalid BGE output")
    return rows


if __name__=="__main__":
    from engine import connect
    from contextlib import closing
    with closing(connect("postgres")) as db:
        rows=[json.loads(r[0]) for r in db.execute("select vec from parts order by pid,seq")]
    if not rows:
        raise SystemExit("No baseline vectors")
    print(worker({"baseline":rows}))
