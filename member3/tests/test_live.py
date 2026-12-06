import http.client
import json
import threading
import time

import pytest

from emulator_driver import Adb, ScopeFilter, UiDriver
from emulator_driver.runner import run_exploration
from emulator_driver.ui import ExplorationStopped
from tests.test_all import login_screens, mk
import live_server


def noop(*_a, **_k):
    pass


def test_explore_emits_screen_tap_and_edge_events():
    events = []
    ui = UiDriver(mk(login_screens()), ScopeFilter(app_package="com.bank.app"),
                  sleep=lambda s: None, on_event=events.append)
    ui.explore()
    kinds = [e["type"] for e in events]
    assert kinds.count("screen") >= 3 and "edge" in kinds and "tap" in kinds
    first = next(e for e in events if e["type"] == "screen")
    assert first["depth"] == 0 and "labels" in first and "id" in first
    edge = next(e for e in events if e["type"] == "edge")
    assert {"from", "label", "to"} <= edge.keys()


def test_should_stop_cancels_between_taps():
    ui = UiDriver(mk(login_screens()), ScopeFilter(app_package="com.bank.app"),
                  sleep=lambda s: None, should_stop=lambda: True)
    with pytest.raises(ExplorationStopped):
        ui.explore()


class StubEmu:
    """Stands in for Emulator so the whole runner flow is tested without a device."""
    log = []

    def __init__(self, avd):
        self.adb = mk(login_screens())

    def start(self, headless=False): StubEmu.log.append("start")
    def install_and_launch(self, apk, pkg): StubEmu.log.append("install")
    def reset_app(self, pkg): StubEmu.log.append("reset")
    def stop(self): StubEmu.log.append("stop")


def test_runner_reports_status_done_and_always_stops_emulator(tmp_path):
    StubEmu.log = []
    events = []
    out = tmp_path / "g.json"
    g = run_exploration(avd="x", apk="a.apk", package="com.bank.app", out=str(out),
                        on_event=events.append, emulator_factory=StubEmu,
                        settle_after_launch=0)
    assert [e["state"] for e in events if e["type"] == "status"][:3] == ["booting", "installing", "exploring"]
    assert events[-2]["type"] == "done" and events[-2]["screens"] == len(g["screens"])
    assert StubEmu.log == ["start", "install", "reset", "stop"]
    assert json.loads(out.read_text())["screens"]


def test_runner_stops_emulator_even_when_cancelled():
    StubEmu.log = []
    events = []
    run_exploration(avd="x", apk="a.apk", package="com.bank.app", on_event=events.append,
                    should_stop=lambda: True, emulator_factory=StubEmu, settle_after_launch=0)
    assert any(e.get("state") == "stopped" for e in events)
    assert StubEmu.log[-1] == "stop"


# ---------- HTTP server ----------
@pytest.fixture
def server():
    gate = threading.Event()

    def fake_run(on_event, should_stop, **params):
        on_event({"type": "status", "state": "exploring", "msg": "go"})
        on_event({"type": "screen", "id": "s1", "depth": 0, "package": "p", "labels": ["A"], "edit_fields": []})
        gate.wait(5)                          # lets the test hold the run open
        if should_stop():
            on_event({"type": "status", "state": "stopped"})
            return
        on_event({"type": "done", "screens": 1, "edges": 0})

    mgr = live_server.RunManager(fake_run, {"avd": "AVD", "apk": "a.apk", "package": "p"})
    srv = live_server.serve(mgr, port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv.server_address[1], gate, mgr
    gate.set()
    srv.shutdown()


def req(port, method, path, origin="http://localhost:3000"):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    c.request(method, path, headers={"Origin": origin} if origin else {})
    return c, c.getresponse()


def read_sse(resp):
    events = []
    ended = False
    buf = b""
    while True:
        chunk = resp.fp.readline()
        if not chunk:
            break
        buf += chunk
        if chunk == b"\n":
            block, buf = buf.decode(), b""
            if block.startswith("event: end"):
                ended = True
                break
            if block.startswith("data: "):
                events.append(json.loads(block[6:]))
    return events, ended


def test_health_run_stream_and_end(server):
    port, gate, _ = server
    _, r = req(port, "GET", "/health")
    body = json.loads(r.read())
    assert body["ok"] and body["avd"] == "AVD" and not body["running"]
    assert r.getheader("Access-Control-Allow-Origin") == "http://localhost:3000"
    _, r = req(port, "POST", "/run")
    assert r.status == 200 and json.loads(r.read())["started"]
    gate.set()
    _, r = req(port, "GET", "/events")
    events, ended = read_sse(r)
    assert ended
    assert [e["type"] for e in events] == ["status", "screen", "done"]


def test_second_run_while_running_is_refused(server):
    port, gate, _ = server
    req(port, "POST", "/run")[1].read()
    _, r = req(port, "POST", "/run")
    assert r.status == 409


def test_stop_cancels_the_run(server):
    port, gate, mgr = server
    req(port, "POST", "/run")[1].read()
    _, r = req(port, "POST", "/stop")
    assert json.loads(r.read())["stopping"] is True
    gate.set()
    _, r = req(port, "GET", "/events")
    events, ended = read_sse(r)
    assert ended and events[-1]["state"] == "stopped"


def test_foreign_origin_is_rejected_and_cannot_start_runs(server):
    port, gate, mgr = server
    _, r = req(port, "POST", "/run", origin="https://evil.example.com")
    assert r.status == 403
    assert not mgr.running


def test_failure_is_streamed_as_error_event():
    def boom(on_event, should_stop, **p):
        raise RuntimeError("adb not found")
    mgr = live_server.RunManager(boom, {"apk": "a.apk", "package": "p"})
    mgr.start()
    time.sleep(0.2)
    assert mgr.events[-1] == {"type": "error", "msg": "RuntimeError: adb not found"}
    assert not mgr.running


def test_attach_mode_does_not_boot_or_stop_the_emulator():
    StubEmu.log = []
    events = []
    g = run_exploration(avd="x", apk="a.apk", package="com.bank.app", on_event=events.append,
                        attach=True, emulator_factory=StubEmu, settle_after_launch=0)
    assert StubEmu.log == ["install", "reset"]        # no "start", no "stop"
    assert events[0]["state"] == "attached" and g["screens"]


def test_cli_min_screens_sets_exit_code(monkeypatch, capsys):
    from emulator_driver import cli

    def fake_run(**kw):
        return {"screens": {"a": {}, "b": {}}, "edges": []}
    monkeypatch.setattr(cli, "run_exploration", fake_run)
    base = ["run", "--attach", "--apk", "a.apk", "--package", "p"]
    assert cli.main(base + ["--min-screens", "2"]) == 0
    assert cli.main(base + ["--min-screens", "3"]) == 1
    assert "expected at least 3" in capsys.readouterr().err
