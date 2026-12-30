"""Serve only the anonymous GamePulse snapshot, on one private IPv4 subnet."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_interface, ip_address, ip_network
from pathlib import Path
from zipfile import ZipFile
from urllib.parse import urlsplit
import sys

ROOT = Path(__file__).resolve().parent
STOP = ROOT / "exports" / "lan.stop"
FILES = ("index.html","GamePulse_Cross.html","GamePulse_Cases.html","results.html","talk.html")
NETS = tuple(map(ip_network, ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")))

def pages(path):
    with ZipFile(path) as z:
        if sorted(z.namelist()) != sorted(FILES):
            raise ValueError("Unexpected archive contents")
        data = {"/"+n:z.read(n) for n in FILES}
    for body in data.values():
        if any(s in body.lower() for s in (b"steamcommunity.com/profiles/",b"backloggd.com/u/",b"postgresql://",b"deepseek_api_key")):
            raise ValueError("Private data in snapshot")
    nav = ('<nav style="display:flex;gap:18px;flex-wrap:wrap;padding:10px 4%;background:#102e42;font:15px system-ui">'+
           ''.join('<a style="color:white" href="'+path+'">'+name+'</a>' for path,name in
           [('/GamePulse_Cross.html','跨平台复核'),('/GamePulse_Cases.html','选题审核'),('/results.html','实验评测'),('/talk.html','答辩演示')])+'</nav>').encode()
    data['/index.html']=data['/index.html'].replace(b'<header>',nav+b'<header>',1)
    data['/']=data['/index.html']
    return data

class Handler(BaseHTTPRequestHandler):
    server_version="GamePulse"
    sys_version=""
    def log_message(self,*args):
        pass
    def do_GET(self):
        if self.headers.get("Host")!=self.server.authority:
            return self.send_error(403)
        path=self.path.partition('?')[0]
        body=self.server.pages.get(path)
        if body is None:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        if self.command=="GET":
            self.wfile.write(body)
    do_HEAD=do_GET

class Server(ThreadingHTTPServer):
    allow_reuse_address=False
    def verify_request(self,sock,client):
        sock.settimeout(8)
        return ip_address(client[0]) in self.network

def serve(addr,port=8765):
    interface=ip_interface(addr)
    if interface.version!=4 or not any(interface.network.subnet_of(n) for n in NETS):
        raise ValueError("Use the private IPv4 address and prefix of your Wi-Fi adapter")
    content=pages(ROOT/"GamePulse_Static.zip")
    STOP.parent.mkdir(exist_ok=True)
    STOP.unlink(missing_ok=True)
    with Server((str(interface.ip),port),Handler) as server:
        server.network=interface.network
        server.pages=content
        server.authority=f"{interface.ip}:{server.server_port}"
        server.timeout=.6
        print(f"GamePulse LAN: http://{server.authority}/   Ctrl+C to stop",flush=True)
        while not STOP.exists():
            server.handle_request()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('interface')
    args=parser.parse_args()
    try:
        serve(args.interface)
    except KeyboardInterrupt:
        pass
    except OSError as e:
        sys.exit(f"Cannot start LAN demo: {e}")
