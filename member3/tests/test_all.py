import pytest
from emulator_driver import Adb, AdbError, Emulator, ScopeFilter, UiDriver, parse_hierarchy
from emulator_driver.ui import screen_fingerprint
from emulator_driver.adb import Result
from tests.fakedevice import FakeDevice, node, screen_xml

EDIT = "android.widget.EditText"
BTN = "android.widget.Button"


def login_screens():
    login = [
        node(EDIT, "", "com.bank.app:id/username", bounds=(100, 300, 900, 400)),
        node(EDIT, "", "com.bank.app:id/password", password=True, bounds=(100, 450, 900, 550)),
        node(BTN, "Login", "com.bank.app:id/login_btn", clickable=True, bounds=(100, 600, 900, 700)),
    ]
    home = [
        node(BTN, "Transfer", "com.bank.app:id/transfer", clickable=True, bounds=(100, 200, 900, 300)),
        node(BTN, "Statements", "com.bank.app:id/stmts", clickable=True, bounds=(100, 350, 900, 450)),
        node(BTN, "Log out", "com.bank.app:id/logout", clickable=True, bounds=(100, 500, 900, 600)),
    ]
    transfer = [node(EDIT, "", "com.bank.app:id/amount", bounds=(100, 200, 900, 300)),
                node(BTN, "Send", "com.bank.app:id/send", clickable=True, bounds=(100, 400, 900, 500))]
    stmts = [node("android.widget.TextView", "Statements", "com.bank.app:id/title", bounds=(0, 0, 900, 100)),
             node(BTN, "Export", "com.bank.app:id/export", clickable=True, bounds=(100, 200, 900, 300))]
    other = [node(BTN, "Open", "x:id/open", pkg="com.google.android.gms", clickable=True, bounds=(100, 200, 900, 300))]
    screens = {"login": login, "home": home, "transfer": transfer, "stmts": stmts, "other": other}
    links = {("login", "com.bank.app:id/login_btn"): "home",
             ("home", "com.bank.app:id/transfer"): "transfer",
             ("home", "com.bank.app:id/stmts"): "stmts",
             ("stmts", "com.bank.app:id/export"): "other"}
    return FakeDevice(screens, links, "login")


def mk(dev):
    return Adb(serial="emulator-5554", transport=dev)


# ---------- parsing ----------
def test_parse_and_find():
    dev = login_screens()
    root = parse_hierarchy(dev.screens["login"] and screen_xml(dev.screens["login"]))
    ui = UiDriver(mk(dev), sleep=lambda s: None)
    assert len(ui.edit_fields(root)) == 2
    assert ui.find(root, text="login").center == (500, 650)
    assert ui.find(root, text="nothing") is None


def test_fingerprint_ignores_text_changes():
    a = parse_hierarchy(screen_xml([node(BTN, "Balance 10", "r:id/b", clickable=True)]))
    b = parse_hierarchy(screen_xml([node(BTN, "Balance 99", "r:id/b", clickable=True)]))
    c = parse_hierarchy(screen_xml([node(BTN, "x", "r:id/other", clickable=True)]))
    assert screen_fingerprint(a) == screen_fingerprint(b) != screen_fingerprint(c)


# ---------- login ----------
def test_fill_login_goes_to_home():
    dev = login_screens()
    ui = UiDriver(mk(dev), sleep=lambda s: None)
    assert ui.fill_login("jack", "Jack@123!") is True
    assert dev.typed == ["jack", "Jack@123\\!"]      # shell metachar escaped
    assert dev.current == "home"


def test_fill_login_no_form_returns_false():
    dev = login_screens()
    dev.stack = ["home"]
    assert UiDriver(mk(dev), sleep=lambda s: None).fill_login("a", "b") is False


def test_text_escapes_spaces():
    dev = login_screens()
    mk(dev).text("hello world")
    assert dev.typed == ["hello%sworld"]


# ---------- exploration ----------
def test_explore_builds_graph_and_skips_dangerous_and_out_of_scope():
    dev = login_screens()
    dev.stack = ["home"]
    ui = UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None)
    g = ui.explore()
    labels = {e[1] for e in g["edges"]}
    assert {"Transfer", "Statements"} <= labels
    assert "Log out" not in labels                    # dangerous, never tapped
    assert not any(s["package"] == "com.google.android.gms" for s in g["screens"].values())
    assert len(g["screens"]) >= 3
    assert dev.current == "home"                      # returned to where it started


def test_explore_respects_max_screens():
    dev = login_screens()
    dev.stack = ["home"]
    g = UiDriver(mk(dev), sleep=lambda s: None).explore(max_screens=2)
    assert len(g["screens"]) <= 2


# ---------- permission dialogs ----------
def test_permission_dialog_dismissed():
    perm = [node(BTN, "Allow", "com.android.permissioncontroller:id/permission_allow_button",
                 pkg="com.google.android.permissioncontroller", clickable=True, bounds=(0, 0, 200, 100))]
    app = [node(BTN, "Go", "com.bank.app:id/go", clickable=True, bounds=(0, 0, 200, 100))]
    dev = FakeDevice({"perm": perm, "app": app},
                     {("perm", "com.android.permissioncontroller:id/permission_allow_button"): "app"}, "perm")
    ui = UiDriver(mk(dev), sleep=lambda s: None)
    assert ui.dismiss_permission_dialogs() == 1
    assert dev.current == "app"


# ---------- vision fallback ----------
def test_vision_fallback_used_when_not_in_tree():
    dev = login_screens()
    dev.stack = ["stmts"]
    calls = []
    ui = UiDriver(mk(dev), sleep=lambda s: None,
                  vision_locator=lambda png, target: calls.append(target) or (500, 250))
    assert ui.tap_text("Download PDF") is True        # not in the tree
    assert calls == ["Download PDF"]
    assert dev.current == "other"                     # tap at (500,250) hit Export


# ---------- adb / emulator ----------
def test_install_failure_raises():
    dev = login_screens()
    dev.install_ok = False
    with pytest.raises(AdbError):
        mk(dev).install("app.apk")


def test_failed_command_raises():
    bad = Adb(transport=lambda a, t: Result(1, b"", b"error: no devices"))
    with pytest.raises(AdbError, match="no devices"):
        bad.shell("ls")


def test_emulator_waits_for_boot_and_snapshots():
    dev = login_screens()
    dev.boot_after = 2
    started = []

    class P:
        def wait(self, timeout=None): return 0
        def kill(self): pass

    t = [0.0]
    emu = Emulator("Pixel_6", adb=mk(dev), popen=lambda cmd, **k: started.append(cmd) or P(),
                   sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
    emu.start(headless=True, boot_timeout=30)
    assert "-no-window" in started[0] and "Pixel_6" in started[0]
    emu.save_snapshot("clean")
    emu.load_snapshot("clean")
    emu.stop()
    assert ["emu", "avd", "snapshot", "save", "clean"] in dev.log


def test_emulator_boot_timeout():
    dev = login_screens()
    dev.boot_after = 10**6
    t = [0.0]
    emu = Emulator("X", adb=mk(dev), popen=lambda *a, **k: None,
                   sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
    with pytest.raises(AdbError, match="booting"):
        emu.wait_for_boot(10)


# ---------- scope filter ----------
def test_scope_default_drops_third_parties():
    s = ScopeFilter()
    for h in ["firebaseio.com", "x.firebaseio.com", "api.stripe.com",
              "www.google-analytics.com", "ssl.google-analytics.com", "app-measurement.com"]:
        assert not s.host_in_scope(h), h
    assert s.host_in_scope("api.mybank.com")


def test_scope_allow_list_and_deny_wins():
    s = ScopeFilter(allow=["*.mybank.com", "10.0.2.2"])
    assert s.host_in_scope("api.mybank.com")
    assert s.host_in_scope("mybank.com")
    assert s.host_in_scope("10.0.2.2:8888")
    assert not s.host_in_scope("evil.com")
    s2 = ScopeFilter(allow=["*"])
    assert not s2.host_in_scope("api.stripe.com")      # deny still wins


def test_scope_urls_and_filter_hosts():
    s = ScopeFilter(allow=["*.mybank.com"])
    assert s.url_in_scope("https://api.mybank.com/v1/login?x=1")
    assert not s.url_in_scope("https://js.stripe.com/v3/")
    assert s.url_in_scope("api.mybank.com/path")
    keep, drop = s.filter_hosts(["a.mybank.com", "b.stripe.com"])
    assert keep == ["a.mybank.com"] and drop == ["b.stripe.com"]
    assert not s.host_in_scope("")


def test_scope_packages():
    assert ScopeFilter(app_package="com.bank.app").package_in_scope("com.bank.app")
    assert not ScopeFilter(app_package="com.bank.app").package_in_scope("com.android.chrome")
    assert not ScopeFilter().package_in_scope("com.google.android.gms")
    assert ScopeFilter().package_in_scope("com.bank.app")


def test_scope_yaml(tmp_path):
    p = tmp_path / "s.yaml"
    p.write_text("allow: ['*.mybank.com']\ndeny: ['*.ads.com']\napp_package: com.bank.app\n")
    s = ScopeFilter.from_yaml(str(p))
    assert s.host_in_scope("api.mybank.com") and not s.host_in_scope("x.ads.com")
    assert s.app_package == "com.bank.app"
    assert not s.host_in_scope("x.stripe.com")


def test_mitm_addon_kills_out_of_scope():
    from emulator_driver.scope import mitmproxy_addon

    class Req:
        pretty_host = "api.stripe.com"
        method = "GET"
    class Flow:
        request = Req()
        killed = False
        def kill(self): self.killed = True
    addon = mitmproxy_addon(ScopeFilter())
    f = Flow(); addon.request(f)
    assert f.killed and addon.dropped == 1


# ---------- regressions found on the real emulator ----------
def test_dump_ui_retries_on_null_root_node():
    dev = login_screens()
    real = dev.__call__
    state = {"n": 0}

    def flaky(args, timeout):
        a = [x for x in args if x not in ("-s", "emulator-5554")]
        if a[:3] == ["exec-out", "uiautomator", "dump"]:
            state["n"] += 1
            if state["n"] <= 3:
                return Result(0, b"ERROR: null root node returned by UiTestAutomationBridge.\n", b"")
        return real(args, timeout)

    adb = Adb(serial="emulator-5554", transport=flaky, sleep=lambda s: None)
    assert "<hierarchy" in adb.dump_ui()
    assert state["n"] == 4


def test_dump_ui_gives_up_with_clear_error():
    bad = Adb(transport=lambda a, t: Result(0, b"ERROR: null root node", b""), sleep=lambda s: None)
    with pytest.raises(AdbError, match="after 3 tries"):
        bad.dump_ui(attempts=3)


def test_install_auto_bypasses_old_target_sdk():
    seen = []

    def t(args, timeout):
        seen.append(list(args))
        if "--bypass-low-target-sdk-block" in args:
            return Result(0, b"Performing Streamed Install\nSuccess\n", b"")
        return Result(1, b"", b"Failure [INSTALL_FAILED_DEPRECATED_SDK_VERSION: ...]")

    Adb(transport=t).install("old.apk")
    assert len(seen) == 2 and "--bypass-low-target-sdk-block" in seen[1]


def test_grouped_permission_screen_with_continue_is_dismissed():
    perm = [node("android.widget.TextView", "Choose what to allow InsecureBankv2 to access", "x:id/t",
                 pkg="com.google.android.permissioncontroller", bounds=(0, 0, 900, 100)),
            node(BTN, "Cancel", "x:id/cancel", pkg="com.google.android.permissioncontroller",
                 clickable=True, bounds=(0, 600, 300, 700)),
            node(BTN, "Continue", "x:id/cont", pkg="com.google.android.permissioncontroller",
                 clickable=True, bounds=(500, 600, 900, 700))]
    app = [node(BTN, "Login", "com.bank.app:id/login_btn", clickable=True, bounds=(0, 0, 200, 100))]
    dev = FakeDevice({"perm": perm, "app": app}, {("perm", "x:id/cont"): "app"}, "perm")
    ui = UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None)
    g = ui.explore()
    assert dev.current == "app"
    assert len(g["screens"]) == 1                    # explored the app, not the system screen
    assert list(g["screens"].values())[0]["package"] == "com.bank.app"


def test_cancel_is_never_tapped_on_permission_screen():
    perm = [node(BTN, "Cancel", "x:id/cancel", pkg="com.google.android.permissioncontroller",
                 clickable=True, bounds=(0, 0, 200, 100))]
    dev = FakeDevice({"perm": perm}, {}, "perm")
    assert UiDriver(mk(dev), sleep=lambda s: None).dismiss_permission_dialogs() == 0


def test_status_bar_in_dump_does_not_hide_the_app():
    """Real Android dumps list com.android.systemui (status bar) alongside the app."""
    status = node("android.widget.FrameLayout", "", "com.android.systemui:id/status_bar",
                  pkg="com.android.systemui", bounds=(0, 0, 900, 60))
    clock = node("android.widget.TextView", "9:01", "com.android.systemui:id/clock",
                 pkg="com.android.systemui", clickable=True, bounds=(0, 0, 100, 60))
    app = [node(EDIT, "", "com.bank.app:id/username", bounds=(100, 300, 900, 400)),
           node(BTN, "Login", "com.bank.app:id/login_btn", clickable=True, bounds=(100, 600, 900, 700))]
    dev = FakeDevice({"login": [status, clock] + app, "home": [status, clock, node(BTN, "Transfer", "com.bank.app:id/t", clickable=True, bounds=(100, 200, 900, 300))]},
                     {("login", "com.bank.app:id/login_btn"): "home"}, "login")
    ui = UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None)
    g = ui.explore()
    assert len(g["screens"]) >= 2
    labels = [l for s in g["screens"].values() for l in s["labels"]]
    assert "9:01" not in labels                      # status bar clock is not an app button
    assert all(s["package"] == "com.bank.app" for s in g["screens"].values())


def test_fingerprint_ignores_status_bar_changes():
    app = node(BTN, "Login", "com.bank.app:id/login_btn", clickable=True)
    a = parse_hierarchy(screen_xml([node(BTN, "9:01", "systemui:id/clock", pkg="com.android.systemui", clickable=True), app]))
    b = parse_hierarchy(screen_xml([app]))
    assert screen_fingerprint(a, "com.bank.app") == screen_fingerprint(b, "com.bank.app")


def test_wait_for_boot_survives_dropped_adb_link_after_snapshot_load():
    """Real emulator: right after `snapshot load` adb is offline / times out for a while."""
    dev = login_screens()
    calls = {"n": 0}

    def flaky(args, timeout):
        a = [x for x in args if x not in ("-s", "emulator-5554")]
        if a[:1] == ["get-state"]:
            calls["n"] += 1
            if calls["n"] <= 2:
                raise AdbError("adb get-state timed out")      # link dropped
            if calls["n"] == 3:
                return Result(0, b"offline\n", b"")
            return Result(0, b"device\n", b"")
        if a[:1] == ["reconnect"]:
            return Result(0, b"", b"")
        return dev(args, timeout)

    t = [0.0]
    emu = Emulator("X", adb=Adb(serial="emulator-5554", transport=flaky),
                   popen=lambda *a, **k: None,
                   sleep=lambda s: t.__setitem__(0, t[0] + s), clock=lambda: t[0])
    emu.wait_for_boot(60)                  # must not raise
    assert calls["n"] >= 4


def test_anr_popup_over_permission_screen_is_handled_with_wait_not_close():
    anr = [node("android.widget.TextView", "System UI isn't responding", "android:id/alertTitle",
                pkg="com.android.systemui", bounds=(0, 300, 900, 400)),
           node(BTN, "Close app", "android:id/aerr_close", pkg="com.android.systemui",
                clickable=True, bounds=(0, 450, 900, 520)),
           node(BTN, "Wait", "android:id/aerr_wait", pkg="com.android.systemui",
                clickable=True, bounds=(0, 540, 900, 610))]
    perm = [node("android.widget.TextView", "Choose what to allow InsecureBankv2 to access", "x:id/t",
                 pkg="com.google.android.permissioncontroller", bounds=(0, 0, 900, 100)),
            node(BTN, "Continue", "x:id/cont", pkg="com.google.android.permissioncontroller",
                 clickable=True, bounds=(500, 700, 900, 780))]
    app = [node(BTN, "Login", "com.bank.app:id/login_btn", clickable=True, bounds=(0, 0, 200, 100))]
    dev = FakeDevice({"anr": anr, "perm": perm, "app": app},
                     {("anr", "android:id/aerr_wait"): "perm", ("perm", "x:id/cont"): "app"}, "anr")
    ui = UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None)
    g = ui.explore()
    assert dev.current == "app"
    assert not any(c[:3] == ["shell", "input", "tap"] and c[3:5] == ["450", "485"] for c in dev.log)  # never Close app
    assert len(g["screens"]) == 1


def test_explore_relaunches_app_when_launcher_is_showing():
    """Real bug: the home screen (launcher) was in front, so explore returned 0 screens."""
    launcher = [node("android.widget.TextView", "Play Store", "l:id/icon",
                     pkg="com.google.android.apps.nexuslauncher", clickable=True, bounds=(0, 0, 100, 100))]
    app = [node(EDIT, "", "com.bank.app:id/username", bounds=(100, 300, 900, 400)),
           node(BTN, "Login", "com.bank.app:id/login_btn", clickable=True, bounds=(100, 600, 900, 700))]
    dev = FakeDevice({"launcher": launcher, "login": app}, {}, "launcher")
    dev.launch_to = "login"
    ui = UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None)
    g = ui.explore()
    assert dev.current == "login"
    assert len(g["screens"]) == 1
    assert list(g["screens"].values())[0]["package"] == "com.bank.app"


def test_out_of_scope_first_screen_does_not_press_back_and_close_the_app():
    other = [node(BTN, "Open", "x:id/o", pkg="com.some.other", clickable=True, bounds=(0, 0, 100, 100))]
    dev = FakeDevice({"other": other}, {}, "other")
    UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None).explore()
    assert ["shell", "input", "keyevent", "KEYCODE_BACK"] not in dev.log


def test_verbose_logs_decisions(capsys):
    dev = login_screens()
    UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None, verbose=True).explore()
    out = capsys.readouterr().out
    assert "[driver] foreground package" in out and "screen" in out


def test_old_sdk_compat_dialog_gets_ok_not_check_for_update():
    """Real dialog on Android 17 for InsecureBankv2: package 'android', buttons 'Check for update' / 'OK'."""
    d = [node("android.widget.TextView",
              "This app was built for an older version of Android. It might not work properly.",
              "android:id/message", pkg="android", bounds=(0, 300, 900, 500)),
         node(BTN, "Check for update", "android:id/button3", pkg="android", clickable=True, bounds=(0, 600, 400, 680)),
         node(BTN, "OK", "android:id/button1", pkg="android", clickable=True, bounds=(500, 600, 900, 680))]
    app = [node(BTN, "Login", "com.bank.app:id/login_btn", clickable=True, bounds=(0, 0, 200, 100))]
    dev = FakeDevice({"dlg": d, "app": app}, {("dlg", "android:id/button1"): "app"}, "dlg")
    ui = UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None)
    g = ui.explore()
    assert dev.current == "app"
    assert len(g["screens"]) == 1
    taps = [c[3:5] for c in dev.log if c[:3] == ["shell", "input", "tap"]]
    assert ["200", "640"] not in taps              # never the "Check for update" button


def test_explore_continues_when_first_back_only_closes_keyboard():
    """Real AndroGoat bug: Back on a form screen only hid the keyboard, so the
    driver thought it was lost and stopped exploring the remaining siblings."""
    home = [node(BTN, "Storage", "com.bank.app:id/a", clickable=True, bounds=(0, 0, 200, 100)),
            node(BTN, "Input", "com.bank.app:id/b", clickable=True, bounds=(0, 200, 200, 300))]
    form = [node(EDIT, "", "com.bank.app:id/f", bounds=(0, 0, 200, 100)),
            node(BTN, "Save", "com.bank.app:id/save", clickable=True, bounds=(0, 200, 200, 300))]
    other = [node(BTN, "Check", "com.bank.app:id/c", clickable=True, bounds=(0, 0, 200, 100))]
    dev = FakeDevice({"home": home, "form": form, "other": other},
                     {("home", "com.bank.app:id/a"): "form", ("home", "com.bank.app:id/b"): "other"}, "home")
    dev.swallow_back = {"form"}
    g = UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None).explore()
    assert {"Storage", "Input"} <= {e[1] for e in g["edges"]}
    assert len(g["screens"]) == 3


def test_explore_survives_screen_that_replaces_itself_and_keyboard():
    """Real AndroGoat bug: SET PIN -> VERIFY PIN replaces itself, so Back from
    VERIFY PIN lands on the main menu. The driver kept pressing Back, left the
    app, and lost the remaining main-menu items."""
    home = [node(BTN, "Set", "com.bank.app:id/set", clickable=True, bounds=(0, 0, 200, 100)),
            node(BTN, "Other", "com.bank.app:id/oth", clickable=True, bounds=(0, 200, 200, 300))]
    setp = [node(BTN, "Next", "com.bank.app:id/next", clickable=True, bounds=(0, 0, 200, 100))]
    ver = [node(EDIT, "", "com.bank.app:id/pin", bounds=(0, 0, 200, 100)),
           node(BTN, "Verify", "com.bank.app:id/ver", clickable=True, bounds=(0, 200, 200, 300))]
    inv = [node(BTN, "Download", "com.bank.app:id/dl", clickable=True, bounds=(0, 0, 200, 100))]
    oth = [node(BTN, "Check", "com.bank.app:id/chk", clickable=True, bounds=(0, 0, 200, 100))]
    launcher = [node(BTN, "App", "l:id/x", pkg="com.launcher", clickable=True, bounds=(0, 0, 100, 100))]
    dev = FakeDevice({"home": home, "set": setp, "ver": ver, "inv": inv, "oth": oth, "launcher": launcher},
                     {("home", "com.bank.app:id/set"): "set", ("set", "com.bank.app:id/next"): "~ver",
                      ("ver", "com.bank.app:id/ver"): "inv", ("home", "com.bank.app:id/oth"): "oth"}, "home")
    dev.stack = ["launcher", "home"]            # one more Back would leave the app
    dev.swallow_back = {"ver"}
    g = UiDriver(mk(dev), ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None).explore()
    assert {"Set", "Other"} <= {e[1] for e in g["edges"]}
    assert dev.current == "home"


# ---------- vision backends ----------
import json as _json
import struct as _struct
import zlib as _zlib


def _png(w, h):
    def chunk(t, d):
        c = _struct.pack(">I", len(d)) + t + d
        return c + _struct.pack(">I", _zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + b"\x00" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", _struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", _zlib.compress(raw)) + chunk(b"IEND", b""))


def test_png_size_reads_header():
    from emulator_driver.vision import png_size
    assert png_size(_png(120, 80)) == (120, 80)


def test_ocr_locator_finds_text_center_and_prefers_exact_line():
    from emulator_driver.vision import OcrLocator
    lines = [("Please VERIFY PIN first", 0, 0, 100, 20), ("Verify pin", 200, 400, 100, 40),
             ("Cancel", 10, 600, 60, 20)]
    loc = OcrLocator(ocr_fn=lambda png: lines)
    assert loc(b"", "verify pin") == (250, 420)       # exact line wins over a partial one
    assert loc(b"", "first") == (50, 10)               # partial match works
    assert loc(b"", "missing") is None
    assert [t[0] for t in loc.list_targets(b"")] == ["Please VERIFY PIN first", "Verify pin", "Cancel"]


class _Resp:
    def __init__(self, text): self._t = text
    def read(self): return _json.dumps({"response": self._t}).encode()
    def __enter__(self): return self
    def __exit__(self, *a): return False


def test_ollama_locator_parses_json_and_rejects_out_of_screen_points():
    from emulator_driver.vision import OllamaVisionLocator
    png = _png(1080, 2400)
    good = OllamaVisionLocator(opener=lambda req, timeout: _Resp('Sure! {"x": 540, "y": 900}'))
    assert good(png, "Login") == (540, 900)
    bad = OllamaVisionLocator(opener=lambda req, timeout: _Resp('{"x": 5000, "y": 10}'))
    assert bad(png, "Login") is None
    nothing = OllamaVisionLocator(opener=lambda req, timeout: _Resp('{"found": false}'))
    assert nothing(png, "Login") is None
    lst = OllamaVisionLocator(opener=lambda req, timeout: _Resp(
        '[{"label": "B", "x": 5, "y": 800}, {"label": "A", "x": 9, "y": 100}, {"label": "Z", "x": -1, "y": 2}]'))
    assert [t[0] for t in lst.list_targets(png)] == ["A", "B"]


def test_explore_uses_vision_targets_when_tree_is_empty():
    """A screen with no UIAutomator nodes (canvas/custom view) is still explorable via vision."""
    blank = [node("android.view.View", "", "", clickable=False, bounds=(0, 0, 1000, 1000))]
    nxt = [node(BTN, "Done", "com.bank.app:id/done", clickable=True, bounds=(0, 0, 200, 100))]
    dev = FakeDevice({"blank": blank, "next": nxt}, {}, "blank")
    real_call = dev.__call__

    def call(args, timeout):
        a = [x for x in args if x not in ("-s", "emulator-5554")]
        if a[:3] == ["shell", "input", "tap"] and dev.current == "blank":
            dev.stack.append("next")                  # vision tap at (500, 500) opens the next screen
            return real_call(["shell", "true"], timeout)
        return real_call(args, timeout)

    class Loc:
        def __call__(self, png, target): return None
        def list_targets(self, png): return [("Open", 500, 500), ("Delete account", 500, 800)]

    from emulator_driver.adb import Adb
    adb = Adb(serial="emulator-5554", transport=call, sleep=lambda s: None)
    adb.screenshot = lambda dest: open(dest, "wb").write(b"x")       # no real device screenshot
    ui = UiDriver(adb, ScopeFilter(app_package="com.bank.app"), sleep=lambda s: None, vision_locator=Loc())
    g = ui.explore()
    assert any(e[1] == "Open" for e in g["edges"])
    assert not any(e[1] == "Delete account" for e in g["edges"])      # dangerous labels still skipped


def test_mitm_addon_judges_https_at_connect_and_writes_report(tmp_path):
    """HTTPS hosts are known at CONNECT time, so no certificate is needed to filter them."""
    import json
    from emulator_driver.scope import mitmproxy_addon

    class Flow:
        def __init__(self, host, method):
            self.request = type("R", (), {"pretty_host": host, "method": method})()
            self.killed = False
        def kill(self): self.killed = True

    out = tmp_path / "r.json"
    addon = mitmproxy_addon(ScopeFilter(), report_path=str(out))
    stripe, ours = Flow("js.stripe.com", "CONNECT"), Flow("api.mybank.example", "CONNECT")
    addon.http_connect(stripe); addon.http_connect(ours)
    addon.request(Flow("js.stripe.com", "CONNECT"))          # CONNECT is not counted twice
    addon.request(Flow("api.mybank.example", "GET"))
    assert stripe.killed and not ours.killed
    addon.done()
    rep = json.loads(out.read_text())
    assert rep["dropped"] == ["js.stripe.com"] and rep["in_scope"] == ["api.mybank.example"]
    assert rep["detail"]["api.mybank.example"]["count"] == 2