"""Loopback-only service. One analysis at a time, private artifacts stay on disk."""
import hmac
import json
import re
import secrets
import threading
import uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .config import Config,ROOT
from .pipeline import analyze,progress
from .apk_validator import validate
from .toolchain import commands
from urllib.parse import urlsplit,parse_qs,unquote
import psutil
import shutil
cfg=Config()
lock=threading.Lock()
token_path=ROOT/".vulnscope/service-token"
token_path.parent.mkdir(parents=True,exist_ok=True)
if not token_path.exists(): token_path.write_text(secrets.token_hex(32))
TOKEN=token_path.read_text().strip()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def reply(self,status,body):
        content=json.dumps(body).encode()
        self.send_response(status); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(content))); self.end_headers(); self.wfile.write(content)
    def authorized(self):
        return hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+TOKEN) and not self.headers.get("Origin")
    def do_GET(self):
        if not self.authorized(): return self.reply(403,{"error":"Forbidden"})
        if self.path=="/health":
            return self.reply(200,dict(available=True,tools={k:bool(v) for k,v in commands(cfg).items()},
                busy=lock.locked(),max_apk_bytes=cfg.apk_bytes))
        if self.path=="/benchmarks":
            return self.reply(200,[dict(id=k,name=v) for k,v in (("hello","Hello World"),("insecurebank","InsecureBankv2"))
                if (ROOT/".vulnscope/benchmarks"/(k+".apk")).exists()])
        match=re.fullmatch("/jobs/([a-f0-9]{32})(/schema)?",self.path)
        if not match: return self.reply(404,{"error":"Unknown job"})
        job=cfg.jobs/match[1]
        file=job/("app_schema.json" if match[2] else "progress.json")
        if match[2] and file.exists():
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(file.stat().st_size))
            self.send_header("Content-Disposition",'attachment; filename="app_schema.json"')
            self.end_headers()
            try:
                with file.open("rb") as stream:
                    shutil.copyfileobj(stream,self.wfile,65536)
            except (BrokenPipeError,ConnectionResetError): pass
            return
        try:
            state=json.loads(file.read_text(encoding="utf-8"))
            if state.get("stage") not in {"completed","partial","failed"} and (not state.get("pid") or not psutil.pid_exists(state["pid"])):
                progress(job,"failed")
                state=dict(stage="failed",reason="Analysis process interrupted")
            self.reply(200,state)
        except (OSError,ValueError): self.reply(404,{"error":"Result unavailable"})
    def do_POST(self):
        if not self.authorized(): return self.reply(403,{"error":"Forbidden"})
        parsed=urlsplit(self.path)
        benchmark=parse_qs(parsed.query).get("benchmark",[None])[0]
        if parsed.path!="/jobs": return self.reply(404,{"error":"Unknown endpoint"})
        try: length=int(self.headers.get("Content-Length","0"))
        except ValueError: return self.reply(400,{"error":"Invalid size"})
        if not benchmark and not 0<length<=cfg.apk_bytes: return self.reply(413,{"error":"APK limit exceeded"})
        if not lock.acquire(False): return self.reply(409,{"error":"Analysis already running"})
        job=cfg.jobs/uuid.uuid4().hex
        try:
            job.mkdir(parents=True)
            self.connection.settimeout(30)
            if benchmark:
                if benchmark not in {"hello","insecurebank"}: raise ValueError("Unknown benchmark")
                shutil.copyfile(ROOT/".vulnscope/benchmarks"/(benchmark+".apk"),job/"upload.apk")
            with (job/"upload.apk").open("ab" if benchmark else "wb") as stream:
                remaining=0 if benchmark else length
                while remaining:
                    chunk=self.rfile.read(min(65536,remaining))
                    if not chunk: raise ValueError("Incomplete upload")
                    stream.write(chunk); remaining-=len(chunk)
            validate(job/"upload.apk",cfg)
            original = benchmark + ".apk" if benchmark else unquote(self.headers.get("X-Apk-Name", ""))
            name = original.replace(chr(92), "/").rsplit("/", 1)[-1]
            if name.isprintable() and len(name) <= 255 and name.lower().endswith(".apk"):
                (job/"input-label.json").write_text(json.dumps({"filename":name}), encoding="utf-8")
            progress(job,"queued")
        except Exception:
            try:
                if job.exists(): progress(job,"failed")
            finally:
                lock.release()
            return self.reply(400,{"error":"APK validation or upload failed"})
        def run():
            try: analyze(job/"upload.apk",cfg,job)
            except Exception: (job/"progress.json").write_text('{"stage":"failed"}')
            finally:
                (job/"upload.apk").unlink(missing_ok=True)
                lock.release()
        threading.Thread(target=run,daemon=True).start()
        self.reply(202,{"id":job.name})
if __name__=="__main__":
    ThreadingHTTPServer(("127.0.0.1",8765),Handler).serve_forever()
