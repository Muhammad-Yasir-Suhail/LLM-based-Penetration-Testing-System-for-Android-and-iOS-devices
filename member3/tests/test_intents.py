"""Screens that tapping cannot reach: exported activities and deep links."""
import zipfile
from pathlib import Path

import pytest

from emulator_driver import Adb, ScopeFilter, UiDriver
from emulator_driver import axml
from emulator_driver.adb import Result
from emulator_driver.runner import _entry_points
from tests.fakedevice import FakeDevice, node

BTN = "android.widget.Button"
PKG = "com.bank.app"
BANK_MANIFEST = (Path(__file__).parent / "data" / "insecurebank_manifest.bin").read_bytes()


# ---------- reading the manifest ----------
def test_exported_activities_are_listed_from_a_real_manifest():
    eps = axml.entry_points(BANK_MANIFEST)
    comps = [a[1] for _, a in eps]
    # InsecureBankv2 exports these four; the launcher screen and the private ones are left out
    assert comps == [f"com.android.insecurebankv2/com.android.insecurebankv2.{n}"
                     for n in ("PostLogin", "DoTransfer", "ViewStatement", "ChangePassword")]
    assert all(args[0] == "-n" for _, args in eps)
    assert [label for label, _ in eps][0] == "intent: PostLogin"


def test_parse_manifest_gives_package_and_filters():
    info = axml.parse_manifest(BANK_MANIFEST)
    assert info["package"] == "com.android.insecurebankv2"
    login = next(a for a in info["activities"] if a["name"].endswith(".LoginActivity"))
    assert login["filters"][0]["actions"] == ["android.intent.action.MAIN"]


def test_unreadable_manifest_gives_nothing_instead_of_crashing():
    for junk in (b"", b"<manifest/>", BANK_MANIFEST[:500], b"\x03\x00\x08\x00" + b"\xff" * 64):
        assert axml.entry_points(junk, "x.y") == []
        assert axml.parse_manifest(junk)["activities"] == []


def _fake_manifest(monkeypatch, activities):
    monkeypatch.setattr(axml, "parse_manifest", lambda m: {"package": PKG, "activities": activities})


def test_deeplinks_relative_names_and_disabled_activities(monkeypatch):
    view = {"actions": ["android.intent.action.VIEW"], "categories": ["android.intent.category.BROWSABLE"],
            "data": [{"scheme": "myapp", "host": "open", "path": "/login"}]}
    _fake_manifest(monkeypatch, [
        {"name": ".Main", "exported": None, "enabled": None, "filters": [
            {"actions": ["android.intent.action.MAIN"], "categories": ["android.intent.category.LAUNCHER"], "data": []}]},
        {"name": "Login", "exported": True, "enabled": None, "filters": [view, view]},         # same link twice
        {"name": "com.other.Off", "exported": True, "enabled": False, "filters": []},          # disabled
        {"name": ".Private", "exported": False, "enabled": None, "filters": [view]},           # not exported
        {"name": ".Implicit", "exported": None, "enabled": None, "filters": [
            {"actions": ["com.x.ACTION"], "categories": [], "data": []}]},                     # filter => exported
        {"name": ".NoFilter", "exported": None, "enabled": None, "filters": []},               # not exported
    ])
    eps = axml.entry_points(b"x", PKG)
    labels = [l for l, _ in eps]
    assert labels == ["intent: Login", "deeplink: myapp://open/login", "intent: Implicit"]
    assert dict(eps)["intent: Login"] == ["-n", f"{PKG}/{PKG}.Login"]                           # "Login" -> package.Login
    assert dict(eps)["deeplink: myapp://open/login"][-2:] == ["myapp://open/login", PKG]


def test_the_list_is_capped(monkeypatch):
    _fake_manifest(monkeypatch, [{"name": f".A{i}", "exported": True, "enabled": None, "filters": []}
                                 for i in range(100)])
    assert len(axml.entry_points(b"x", PKG)) == 40


def test_runner_reads_the_apk_and_survives_a_bad_one(tmp_path):
    good = tmp_path / "a.apk"
    with zipfile.ZipFile(good, "w") as z:
        z.writestr("AndroidManifest.xml", BANK_MANIFEST)
    assert len(_entry_points(str(good), "com.android.insecurebankv2")) == 4
    assert _entry_points(str(tmp_path / "missing.apk"), "p.q") == []
    notzip = tmp_path / "b.apk"
    notzip.write_bytes(b"nope")
    assert _entry_points(str(notzip), "p.q") == []


# ---------- opening them on a device ----------
class IntentDevice(FakeDevice):
    """Adds `am start` / `am force-stop`: opens screens by component or link."""

    def __init__(self, *a, intents=None, **kw):
        super().__init__(*a, **kw)
        self.intents = intents or {}
        self.started = []

    def __call__(self, args, timeout):
        a = [x for x in args if x not in ("-s", "emulator-5554")]
        if a[:3] == ["shell", "am", "force-stop"]:
            self.log.append(a)
            self.stack = ["launcher"]
            return Result(0, b"", b"")
        if a[:3] == ["shell", "am", "start"]:
            self.log.append(a)
            key = " ".join(a[3:])
            self.started.append(key)
            target = self.intents.get(key)
            if target is None:
                return Result(0, b"Starting: Intent\nError type 3\nError: Activity class does not exist.\n", b"")
            self.stack = [target]
            return Result(0, b"Starting: Intent\n", b"")
        return super().__call__(args, timeout)


def bank_device():
    main = [node(BTN, "Open", f"{PKG}:id/open", clickable=True, bounds=(100, 200, 900, 300))]
    detail = [node(BTN, "Back", f"{PKG}:id/back", clickable=True, bounds=(100, 200, 900, 300))]
    secret = [node(BTN, "Transfer", f"{PKG}:id/t", clickable=True, bounds=(100, 300, 900, 400))]
    link = [node(BTN, "Welcome", f"{PKG}:id/w", clickable=True, bounds=(100, 400, 900, 500))]
    other = [node(BTN, "Open", "x:id/o", pkg="com.google.android.apps.nexuslauncher", clickable=True,
                  bounds=(100, 200, 900, 300))]
    return IntentDevice(
        {"main": main, "detail": detail, "secret": secret, "link": link, "launcher": other},
        {("main", f"{PKG}:id/open"): "detail"}, "main",
        intents={f"-n {PKG}/{PKG}.Secret": "secret",
                 "-a android.intent.action.VIEW -c android.intent.category.BROWSABLE -d myapp://open/x " + PKG: "link"})


def driver(dev):
    return UiDriver(Adb(serial="emulator-5554", transport=dev), ScopeFilter(app_package=PKG), sleep=lambda s: None)


EPS = [("intent: Secret", ["-n", f"{PKG}/{PKG}.Secret"]),
       ("deeplink: myapp://open/x", ["-a", "android.intent.action.VIEW", "-c", "android.intent.category.BROWSABLE",
                                     "-d", "myapp://open/x", PKG]),
       ("intent: Ghost", ["-n", f"{PKG}/{PKG}.Ghost"])]


def test_screens_that_taps_cannot_reach_are_found_and_linked_from_the_main_screen():
    dev = bank_device()
    g = driver(dev).explore(entry_points=EPS)
    names = {i: s for i, s in g["screens"].items()}
    assert len(names) == 4                                   # main, detail (by tap), secret, link (by intent)
    by_label = {e[1]: e for e in g["edges"]}
    assert "Open" in by_label and "intent: Secret" in by_label and "deeplink: myapp://open/x" in by_label
    main_fp = by_label["Open"][0]
    assert by_label["intent: Secret"][0] == main_fp          # edges start at the main screen
    assert g["screens"][by_label["intent: Secret"][2]]["entry"] == "intent: Secret"
    assert "entry" not in g["screens"][main_fp]               # tapped screens carry no marker
    assert "intent: Ghost" not in by_label                    # the one that failed to open adds nothing
    assert any(c[:3] == ["shell", "am", "force-stop"] for c in dev.log)


def test_without_entry_points_nothing_is_launched():
    dev = bank_device()
    g = driver(dev).explore()
    assert dev.started == [] and len(g["screens"]) == 2


def test_a_screen_already_found_by_tapping_gets_an_edge_but_no_duplicate():
    dev = bank_device()
    dev.intents[f"-n {PKG}/{PKG}.Detail"] = "detail"
    g = driver(dev).explore(entry_points=[("intent: Detail", ["-n", f"{PKG}/{PKG}.Detail"])])
    assert len(g["screens"]) == 2
    assert {e[1] for e in g["edges"]} == {"Open", "intent: Detail"}
    assert all("entry" not in s for s in g["screens"].values())


def test_an_intent_that_lands_outside_the_app_is_skipped():
    dev = bank_device()
    dev.intents[f"-n {PKG}/{PKG}.Picker"] = "launcher"
    g = driver(dev).explore(entry_points=[("intent: Picker", ["-n", f"{PKG}/{PKG}.Picker"])])
    assert len(g["screens"]) == 2 and not any(e[1] == "intent: Picker" for e in g["edges"])


def test_awkward_characters_are_quoted_for_the_device_shell():
    dev = bank_device()
    driver(dev).explore(entry_points=[("deeplink: x", ["-d", "myapp://a?b=1&c=2", "-n", "p/q$Inner"])])
    sent = [c for c in dev.log if c[:3] == ["shell", "am", "start"]][0]
    assert "'myapp://a?b=1&c=2'" in sent and "'p/q$Inner'" in sent


def test_stop_request_ends_the_intent_phase():
    from emulator_driver.ui import ExplorationStopped
    dev = bank_device()
    ui = driver(dev)
    ui.should_stop = lambda: len(dev.started) >= 1
    with pytest.raises(ExplorationStopped):
        ui.explore(entry_points=EPS)
    assert len(dev.started) == 1


def test_max_screens_also_limits_the_intent_phase():
    dev = bank_device()
    g = driver(dev).explore(max_screens=3, entry_points=EPS)
    assert len(g["screens"]) <= 3


# ---------- every entry point is reported, even when it shows no screen ----------
def test_report_says_what_happened_to_every_entry_point():
    dev = bank_device()
    dev.intents[f"-n {PKG}/{PKG}.Handler"] = "launcher"          # finishes at once: home screen comes back
    dev.intents[f"-n {PKG}/{PKG}.Detail"] = "detail"             # a screen the taps already found
    dev.intents[f"-n {PKG}/{PKG}.Home"] = "main"                 # the main screen itself
    eps = EPS + [("intent: Handler", ["-n", f"{PKG}/{PKG}.Handler"]),
                 ("intent: Detail", ["-n", f"{PKG}/{PKG}.Detail"]),
                 ("intent: Home", ["-n", f"{PKG}/{PKG}.Home"])]
    g = driver(dev).explore(entry_points=eps)
    result = {r["entry"]: r["result"] for r in g["entry_points"]}
    assert result == {"intent: Secret": "new_screen", "deeplink: myapp://open/x": "new_screen",
                      "intent: Ghost": "failed", "intent: Handler": "no_screen",
                      "intent: Detail": "known_screen", "intent: Home": "known_screen"}
    ghost = next(r for r in g["entry_points"] if r["entry"] == "intent: Ghost")
    assert "does not exist" in ghost["detail"]
    assert next(r for r in g["entry_points"] if r["entry"] == "intent: Secret")["screen"] in g["screens"]


def test_no_edge_from_the_main_screen_to_itself():
    dev = bank_device()
    dev.intents[f"-n {PKG}/{PKG}.Home"] = "main"
    g = driver(dev).explore(entry_points=[("intent: Home", ["-n", f"{PKG}/{PKG}.Home"])])
    assert all(e[0] != e[2] for e in g["edges"])
    assert g["entry_points"][0]["result"] == "known_screen"


def test_graph_has_no_entry_points_key_when_the_phase_is_off():
    g = driver(bank_device()).explore()
    assert "entry_points" not in g


def test_events_tell_the_page_about_each_entry():
    dev = bank_device()
    events = []
    ui = driver(dev)
    ui.on_event = events.append
    ui.explore(entry_points=EPS[:1])
    assert {"type": "entry", "label": "intent: Secret", "result": "new_screen"} in events
