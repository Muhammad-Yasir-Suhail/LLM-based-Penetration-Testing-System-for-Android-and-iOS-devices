"""Local live-demo server for the website's Dynamic Recon page.

    python live_server.py --avd Pixel_6_API_33 --apk AndroGoat.apk --package owasp.sat.agoat

The page's "Run" button calls POST /run; progress streams back over
Server-Sent Events (GET /events) and the page draws the screen graph as it grows.

Safety: binds to 127.0.0.1 only, accepts browser requests only from localhost
pages, and the browser can NOT choose what runs. The AVD, APK and package are
fixed by the command line above, so a web page cannot make this execute anything.
"""
from __future__ import annotations

import argparse
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

_LOCAL_ORIGIN = re.compile(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$")


class RunManager:
    def __init__(self, run_fn, params: dict):
        self._run_fn = run_fn
        self.params = params
        self.events: list[dict] = []
        self.running = False
        self._stop = threading.Event()
        self._cond = threading.Condition()
        self._thread: threading.Thread | None = None

    def _push(self, event: dict) -> None:
        with self._cond:
            self.events.append(event)
            self._cond.notify_all()

    def start(self) -> bool:
        with self._cond:
            if self.running:
                return False
            self.running = True
            self.events = []
            self._stop.clear()
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> bool:
        if not self.running:
            return False
        self._stop.set()
        return True

    def _work(self) -> None:
        try:
            self._run_fn(on_event=self._push, should_stop=self._stop.is_set, **self.params)
        except Exception as e:                       # show the failure in the page
            self._push({"type": "error", "msg": f"{type(e).__name__}: {e}"})
        finally:
            with self._cond:
                self.running = False
                self._cond.notify_all()

    def wait_events(self, start: int, timeout: float = 15.0):
        """Block until there are events past `start`, the run ends, or timeout."""
        with self._cond:
            if len(self.events) <= start and self.running:
                self._cond.wait(timeout)
            return list(self.events[start:])


def make_handler(manager: RunManager):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):                   # keep the console quiet
            pass

        def _cors(self) -> None:
            origin = self.headers.get("Origin", "")
            if _LOCAL_ORIGIN.match(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")

        def _json(self, code: int, body: dict) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self._cors()
            self.end_headers()
            self.wfile.write(data)

        def _origin_ok(self) -> bool:
            o = self.headers.get("Origin")
            return o is None or bool(_LOCAL_ORIGIN.match(o))

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            if not self._origin_ok():
                return self._json(403, {"error": "origin not allowed"})
            url = urlparse(self.path)
            if url.path == "/health":
                p = manager.params
                return self._json(200, {"ok": True, "running": manager.running,
                                        "avd": p.get("avd"), "package": p.get("package")})
            if url.path == "/events":
                return self._sse(int(parse_qs(url.query).get("from", ["0"])[0]))
            self._json(404, {"error": "not found"})

        def do_POST(self):
            if not self._origin_ok():
                return self._json(403, {"error": "origin not allowed"})
            n = int(self.headers.get("Content-Length") or 0)
            if n:
                self.rfile.read(n)                    # body is ignored on purpose
            if self.path == "/run":
                ok = manager.start()
                return self._json(200 if ok else 409,
                                  {"started": ok} if ok else {"started": False, "error": "a run is already in progress"})
            if self.path == "/stop":
                return self._json(200, {"stopping": manager.stop()})
            self._json(404, {"error": "not found"})

        def _sse(self, start: int) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self._cors()
            self.end_headers()
            i = start
            try:
                while True:
                    events = manager.wait_events(i)
                    for e in events:
                        self.wfile.write(f"data: {json.dumps(e)}\n\n".encode())
                        i += 1
                    if not events:
                        if not manager.running:
                            self.wfile.write(b"event: end\ndata: {}\n\n")
                            self.wfile.flush()
                            return
                        self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                return

    return Handler


def serve(manager: RunManager, port: int = 8765, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(manager))


def main(argv=None) -> None:
    from emulator_driver.runner import run_exploration
    ap = argparse.ArgumentParser(description="Local live-demo server for the Dynamic Recon page")
    ap.add_argument("--avd", required=True)
    ap.add_argument("--apk", required=True)
    ap.add_argument("--package", required=True)
    ap.add_argument("--user")
    ap.add_argument("--password")
    ap.add_argument("--scope", default=None)
    ap.add_argument("--vision", default=None)
    ap.add_argument("--out", default="screen_graph_live.json")
    ap.add_argument("--headless", action="store_true", help="hide the emulator window (default: visible)")
    ap.add_argument("--verbose", action="store_true", help="print every driver decision in this terminal")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    params = dict(avd=a.avd, apk=a.apk, package=a.package, user=a.user, password=a.password,
                  scope_path=a.scope, vision=a.vision, out=a.out, headless=a.headless, verbose=a.verbose)
    srv = serve(RunManager(run_exploration, params), a.port)
    print(f"Live demo server on http://127.0.0.1:{a.port}  (AVD {a.avd}, app {a.package})")
    print("Open http://localhost:3000/dynamic-recon and press Run. Ctrl+C to quit.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("bye")


if __name__ == "__main__":
    main()
