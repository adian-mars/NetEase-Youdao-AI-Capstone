"""Per-user Windows DPAPI store. Only setup reads an interactive secret."""
import ctypes as ct
import getpass
import os
from pathlib import Path
import sys
import tempfile


class Blob(ct.Structure):
    _fields_ = [("size",ct.c_uint32),("data",ct.c_void_p)]


def protect(raw, decrypt=False):
    if sys.platform!="win32":
        raise RuntimeError("Local key storage requires Windows")
    buf=ct.create_string_buffer(raw)
    src=Blob(len(raw),ct.addressof(buf))
    dst=Blob()
    lib=ct.WinDLL("crypt32",use_last_error=True)
    fn=lib.CryptUnprotectData if decrypt else lib.CryptProtectData
    fn.argtypes=[ct.POINTER(Blob),ct.c_void_p,ct.c_void_p,ct.c_void_p,
                 ct.c_void_p,ct.c_uint32,ct.POINTER(Blob)]
    fn.restype=ct.c_int
    if not fn(ct.byref(src),None,None,None,None,1,ct.byref(dst)):
        raise RuntimeError("Windows DPAPI failed. Run setup again under your Windows account.")
    try:
        return ct.string_at(dst.data,dst.size)
    finally:
        ct.memset(dst.data,0,dst.size)
        ct.windll.kernel32.LocalFree(ct.c_void_p(dst.data))


def location():
    if sys.platform=="win32" and os.getenv("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"])/"ThreadLens"/"deepseek.dpapi"
    return None


def saved():
    p=location()
    return p is not None and p.is_file()


def read_key():
    if os.getenv("DEEPSEEK_API_KEY"):
        return os.environ["DEEPSEEK_API_KEY"].strip()
    if not location():
        return ""
    for p in (location(), Path.home()/"AppData"/"Local"/"ThreadLens"/"deepseek.dpapi",
              location().parent.parent/"GamePulse"/"deepseek.dpapi",
              Path.home()/"AppData"/"Local"/"GamePulse"/"deepseek.dpapi"):
        if p.is_file():
            return protect(p.read_bytes(),True).decode("ascii")
    return ""


def store_key(key):
    p=location()
    if not p or not key.isascii() or not key.isprintable() or " " in key or not key.startswith("sk-") or len(key)<16:
        raise ValueError("Check the key format and Windows account. Nothing was saved.")
    raw=key.encode("ascii")
    binary=protect(raw)
    if protect(binary,True)!=raw:
        raise RuntimeError("DPAPI verification failed")
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(binary)
    Path(f.name).replace(p)


def main():
    command=sys.argv[1:] or ["setup"]
    if command==["status"]:
        print("Saved key readable:",bool(read_key()))
    elif command==["setup"]:
        if not sys.stdin.isatty():
            raise SystemExit("Run in an interactive PowerShell window.")
        if saved() and input("Replace saved ThreadLens key? [y/N] ").lower()!="y":
            return
        key=getpass.getpass("DeepSeek API Key (hidden, Enter cancels): ").strip()
        if not key:
            return
        store_key(key)
        print("PASS: key saved and verified locally. No API request.")
    else:
        raise SystemExit("Usage: deepseek_key.py [setup|status]")
    if os.getenv("DEEPSEEK_API_KEY"):
        print("Note: DEEPSEEK_API_KEY in this shell takes priority.")


if __name__=="__main__":
    main()
