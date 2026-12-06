"""Local live-demo server for the website's Dynamic Recon page.

    python live_server.py --avd Pixel_6_API_33 --apk AndroGoat.apk --package owasp.sat.agoat

The page's "Run" button calls POST /run; progress streams back over
Server-Sent Events (GET /events) and the page draws the screen graph as it grows.

Safety: binds to 127.0.0.1 only and accepts browser requests only from localhost
pages. The AVD is fixed by the command line. The page can add an app (upload an
APK + package + optional login, see app_store.py) and then pick one registered app
by id; it can never send a file path or a command.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from app_store import AppError, AppStore


class _CountingReader:
    """Wraps a stream and counts how many bytes were read from it."""

    def __init__(self, stream):
        self._s, self.count = stream, 0

    def read(self, n=-1):
        data = self._s.read(n)
        self.count += len(data)
        return data


def _drain(stream, remaining: int, limit: int = 400 * 1024 * 1024) -> None:
    """Discard up to `remaining` unread bytes of a request body (bounded)."""
    remaining = min(remaining, limit)
    while remaining > 0:
        chunk = stream.read(min(65536, remaining))
        if not chunk:
            break
        remaining -= len(chunk)

_LOCAL_ORIGIN = re.compile(r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$")
_ORIGIN_SHAPE = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d+)?$")


def parse_allowed_origins(values) -> frozenset:
    """Exact web addresses (https://name.vercel.app) that may drive this server in the browser.
    No wildcards: any other website could otherwise start your emulator and install apps."""
    out = set()
    for v in values or []:
        for item in str(v).split(","):
            item = item.strip().rstrip("/")
            if not item:
                continue
            if not _ORIGIN_SHAPE.match(item):
                raise ValueError(f"not a valid origin (use https://your-site.vercel.app, no path or *): {item!r}")
            out.add(item.lower())
    return frozenset(out)


class RunManager:
    def __init__(self, run_fn, params: dict):
        self._run_fn = run_fn
        self.params = params
        self.active: dict = dict(params)
        self.current_app_id: str | None = None
        self.events: list[dict] = []
        self.running = False
        self._stop = threading.Event()
        self._cond = threading.Condition()
        self._thread: threading.Thread | None = None

    def _push(self, event: dict) -> None:
        with self._cond:
            self.events.append(event)
            self._cond.notify_all()

    def start(self, extra: dict | None = None, app_id: str | None = None) -> bool:
        with self._cond:
            if self.running:
                return False
            self.running = True
            self.active = {**self.params, **(extra or {})}
            self.current_app_id = app_id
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
            self._run_fn(on_event=self._push, should_stop=self._stop.is_set, **self.active)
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


def make_handler(manager: RunManager, store: AppStore | None = None, allowed_origins=frozenset()):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):                   # keep the console quiet
            pass

        def _trusted(self, origin: str) -> bool:
            return bool(_LOCAL_ORIGIN.match(origin)) or origin.lower() in allowed_origins

        def _cors(self) -> None:
            origin = self.headers.get("Origin", "")
            if self._trusted(origin):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, DELETE, OPTIONS")
                self.send_header("Access-Control-Allow-Headers",
                                 "Content-Type, X-App-Name, X-App-Package, X-App-User, X-App-Pass")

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
            return o is None or self._trusted(o)

        def do_OPTIONS(self):
            self.send_response(204)
            self._cors()
            # Chrome asks before a public website talks to a server on this computer
            if (self.headers.get("Access-Control-Request-Private-Network") == "true"
                    and self._trusted(self.headers.get("Origin", ""))):
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            if not self._origin_ok():
                return self._json(403, {"error": "origin not allowed"})
            url = urlparse(self.path)
            if url.path == "/health":
                p = manager.params
                return self._json(200, {"ok": True, "running": manager.running,
                                        "avd": p.get("avd"), "package": p.get("package"),
                                        "running_app": manager.current_app_id})
            if url.path == "/apps":
                return self._json(200, {"apps": store.list() if store else []})
            if url.path == "/events":
                return self._sse(int(parse_qs(url.query).get("from", ["0"])[0]))
            self._json(404, {"error": "not found"})

        def _read_json(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if not n:
                return {}
            raw = self.rfile.read(min(n, 65536))
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except ValueError:
                return {}
            return data if isinstance(data, dict) else {}

        def _hdr(self, name: str) -> str | None:
            v = self.headers.get(name)
            return unquote(v) if v is not None else None

        def do_POST(self):
            if not self._origin_ok():
                return self._json(403, {"error": "origin not allowed"})
            if self.path == "/apps":
                if store is None:
                    return self._json(404, {"error": "not found"})
                n = int(self.headers.get("Content-Length") or 0)
                counter = _CountingReader(self.rfile)
                try:
                    app = store.add_from_stream(
                        counter, n, name=self._hdr("X-App-Name"), package=self._hdr("X-App-Package"),
                        user=self._hdr("X-App-User"), password=self._hdr("X-App-Pass"))
                except AppError as e:
                    # Read the rest of the upload before answering. If the reply goes out while the
                    # browser is still sending, the connection resets and the page only shows
                    # "could not reach the server" instead of the real reason.
                    _drain(self.rfile, n - counter.count)
                    self.close_connection = True
                    return self._json(400, {"error": str(e)})
                return self._json(201, app)
            body = self._read_json()
            if self.path == "/run":
                extra, app_id = None, None
                wanted = body.get("app_id")
                if wanted is not None:
                    app = store.get(str(wanted)) if store else None
                    if app is None:
                        return self._json(404, {"started": False, "error": "that app is not registered"})
                    try:
                        store.ensure_signed(app["id"])
                    except AppError as e:
                        return self._json(400, {"started": False, "error": str(e)})
                    extra = {k: app.get(k) for k in ("apk", "package", "user", "password")}
                    app_id = app["id"]
                elif not (manager.params.get("apk") and manager.params.get("package")):
                    return self._json(400, {"started": False, "error": "choose an app first (Add app)"})
                ok = manager.start(extra, app_id)
                return self._json(200 if ok else 409,
                                  {"started": ok} if ok else {"started": False, "error": "a run is already in progress"})
            if self.path == "/stop":
                return self._json(200, {"stopping": manager.stop()})
            self._json(404, {"error": "not found"})

        def do_DELETE(self):
            if not self._origin_ok():
                return self._json(403, {"error": "origin not allowed"})
            m = re.fullmatch(r"/apps/([0-9a-f]{10}|builtin)", self.path)
            if not m or store is None:
                return self._json(404, {"error": "not found"})
            if manager.running and manager.current_app_id == m.group(1):
                return self._json(409, {"error": "this app is running right now, stop it first"})
            try:
                gone = store.delete(m.group(1))
            except AppError as e:
                return self._json(400, {"error": str(e)})
            return self._json(200 if gone else 404, {"deleted": gone})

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


def serve(manager: RunManager, port: int = 8765, host: str = "127.0.0.1",
          store: AppStore | None = None, allowed_origins=frozenset()) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(manager, store, allowed_origins))


def main(argv=None) -> None:
    from emulator_driver.runner import run_exploration
    ap = argparse.ArgumentParser(description="Local live-demo server for the Dynamic Recon page")
    ap.add_argument("--avd", required=True)
    ap.add_argument("--apk", help="optional default app (the page can also add apps itself)")
    ap.add_argument("--package", help="package of the default app")
    ap.add_argument("--apps-dir", default="apps_store", help="where apps added from the page are kept")
    ap.add_argument("--user")
    ap.add_argument("--password")
    ap.add_argument("--scope", default=None)
    ap.add_argument("--vision", default=None)
    ap.add_argument("--out", default="screen_graph_live.json")
    ap.add_argument("--headless", action="store_true", help="hide the emulator window (default: visible)")
    ap.add_argument("--verbose", action="store_true", help="print every driver decision in this terminal")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--allow-origin", action="append", default=[], metavar="URL",
                    help="also let this exact website drive the server, e.g. https://your-site.vercel.app "
                         "(repeatable; or set VULNSCOPE_ALLOW_ORIGINS, comma separated)")
    a = ap.parse_args(argv)
    if bool(a.apk) != bool(a.package):
        ap.error("--apk and --package go together (or give neither and add apps from the page)")
    params = dict(avd=a.avd, scope_path=a.scope, vision=a.vision, out=a.out,
                  headless=a.headless, verbose=a.verbose)
    store = AppStore(a.apps_dir)
    if a.apk:
        params.update(apk=a.apk, package=a.package, user=a.user, password=a.password)
        store.add_builtin(a.apk, a.package, a.user, a.password)
    try:
        allowed = parse_allowed_origins(a.allow_origin + [os.environ.get("VULNSCOPE_ALLOW_ORIGINS", "")])
    except ValueError as e:
        ap.error(str(e))
    srv = serve(RunManager(run_exploration, params), a.port, store=store, allowed_origins=allowed)
    print(f"Live demo server on http://127.0.0.1:{a.port}  (AVD {a.avd}, default app {a.package or 'none'})")
    if allowed:
        print("Also trusting these sites (open them on THIS computer): " + ", ".join(sorted(allowed)))
    print("Open http://localhost:3000/dynamic-recon, add an app or pick one, and press Run. Ctrl+C to quit.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("bye")


if __name__ == "__main__":
    main()
