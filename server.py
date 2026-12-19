"""Run the local, read-only service. No wallet signing or write-chain RPC."""
import argparse, json, os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from engine import check_live
from demo import run_demo
from ledger import Ledger

WEB=Path(__file__).parent/"web"
MAX_BODY=16000
def handler(ledger,endpoints,port):
    lock=threading.BoundedSemaphore(4)
    hosts={f"127.0.0.1:{port}",f"localhost:{port}"}
    class Handler(BaseHTTPRequestHandler):
        def reply(self,status,body,mime="application/json"):
            raw=json.dumps(body,ensure_ascii=False).encode() if mime=="application/json" else body
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers(); self.wfile.write(raw)
        def authorized(self):
            h=self.headers.get("Host","")
            origin=self.headers.get("Origin")
            return h in hosts and (origin is None or origin==f"http://{h}")
        def do_GET(self):
            if not self.authorized(): return self.reply(403,{"error":"Local origin only"})
            files={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","application/javascript"),"/style.css":("style.css","text/css")}
            if self.path in files:
                f,m=files[self.path]; return self.reply(200,(WEB/f).read_bytes(),m)
            if self.path=="/api/health": return self.reply(200,{"service":"ProofMesh","rpc_configured":len(endpoints),"live_tested":False})
            if self.path=="/api/history": return self.reply(200,{"records":ledger.history()})
            return self.reply(404,{"error":"Not found"})
        def do_POST(self):
            if not self.authorized(): return self.reply(403,{"error":"Local origin only"})
            if self.headers.get_content_type()!="application/json": return self.reply(415,{"error":"JSON required"})
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<size<=MAX_BODY: return self.reply(413,{"error":"Payload too large or empty"})
                data=json.loads(self.rfile.read(size))
                if not isinstance(data,dict): raise ValueError("Expected JSON object")
                if self.path=="/api/demo":
                    return self.reply(200,run_demo(data.get("case")))
                if self.path!="/api/check": return self.reply(404,{"error":"Not found"})
                if not lock.acquire(blocking=False): return self.reply(429,{"error":"Try again later"})
                try: return self.reply(200,ledger.record(check_live(data,endpoints)))
                finally: lock.release()
            except (ValueError,TypeError) as e: return self.reply(400,{"error":str(e)})
            except Exception: return self.reply(500,{"error":"Local service error; no verification completed"})
        def log_message(self,*args): pass
    return Handler

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=8765)
    p.add_argument("--db",default="proofmesh.sqlite3")
    a=p.parse_args()
    endpoints=[os.getenv("PROOFMESH_RPC_A","https://api.mainnet.solana.com"),os.getenv("PROOFMESH_RPC_B","")]
    endpoints=[x for x in endpoints if x]
    srv=ThreadingHTTPServer(("127.0.0.1",a.port),handler(Ledger(a.db),endpoints,a.port))
    print(f"ProofMesh local server: http://127.0.0.1:{a.port}",flush=True)
    srv.serve_forever()
if __name__=="__main__": main()
