"""UIAutomator-based screen driver.

Reads the layout hierarchy, finds elements, fills login forms, taps buttons
and explores screens. A *vision fallback* hook lets you plug in a screenshot
based locator (e.g. a VLM) for screens whose elements are not in the tree
(custom views, canvas, games, Flutter without semantics).
"""
from __future__ import annotations

import hashlib
import re
import shlex
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable, Optional

from lxml import etree

from .adb import Adb
from .scope import ScopeFilter

_BOUNDS = re.compile(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]")

PERMISSION_BUTTON_IDS = (
    "com.android.permissioncontroller:id/permission_allow_foreground_only_button",
    "com.android.permissioncontroller:id/permission_allow_one_time_button",
    "com.android.permissioncontroller:id/permission_allow_button",
    "com.android.packageinstaller:id/permission_allow_button",
)
PERMISSION_TEXTS = ("while using the app", "allow all", "allow", "only this time", "continue", "ok")
# newer Android versions show a grouped "Choose what to allow X to access" screen
PERMISSION_SCREEN_HINTS = ("choose what to allow", "to access", "allow all")
# "System UI isn't responding" / "<app> isn't responding": a slow emulator shows this over
# the app. The safe answer is always Wait (never Close app).
# Android 14+ shows this over apps that target an old SDK (e.g. InsecureBankv2, SDK 22).
# Answer is OK; never "Check for update" (it opens the Play Store).
OLD_SDK_HINTS = ("built for an older version of android", "older version of android")
ANR_HINTS = ("isn't responding", "isn’t responding", "not responding", "has stopped")
USER_FIELD_HINTS = ("user", "email", "login", "phone", "mobile", "account", "name", "id")
PASS_FIELD_HINTS = ("pass", "pin", "pwd", "secret")
SUBMIT_HINTS = ("login", "log in", "sign in", "signin", "submit", "continue", "next", "enter")
# never tap these while exploring: they leave the test or destroy data
DANGEROUS_HINTS = ("delete", "remove account", "log out", "logout", "sign out", "uninstall",
                   "factory reset", "wipe")


@dataclass
class UiNode:
    cls: str
    text: str
    desc: str
    res_id: str
    package: str
    clickable: bool
    enabled: bool
    focusable: bool
    password: bool
    scrollable: bool
    bounds: tuple[int, int, int, int]
    children: list["UiNode"] = field(default_factory=list)

    @property
    def center(self) -> tuple[int, int]:
        l, t, r, b = self.bounds
        return (l + r) // 2, (t + b) // 2

    @property
    def label(self) -> str:
        return (self.text or self.desc or self.res_id.split("/")[-1]).strip()

    @property
    def is_edit(self) -> bool:
        return "EditText" in self.cls or "TextInputEditText" in self.cls

    def walk(self) -> Iterable["UiNode"]:
        yield self
        for c in self.children:
            yield from c.walk()


def _node_from_el(el) -> UiNode:
    m = _BOUNDS.match(el.get("bounds", "")) or None
    b = tuple(int(g) for g in m.groups()) if m else (0, 0, 0, 0)
    return UiNode(
        cls=el.get("class", ""), text=el.get("text", ""),
        desc=el.get("content-desc", ""), res_id=el.get("resource-id", ""),
        package=el.get("package", ""),
        clickable=el.get("clickable") == "true", enabled=el.get("enabled") != "false",
        focusable=el.get("focusable") == "true", password=el.get("password") == "true",
        scrollable=el.get("scrollable") == "true", bounds=b)


def parse_hierarchy(xml: str) -> UiNode:
    root_el = etree.fromstring(xml.encode("utf-8") if isinstance(xml, str) else xml)

    def build(el) -> UiNode:
        n = _node_from_el(el)
        n.children = [build(c) for c in el if c.tag == "node"]
        return n

    root = UiNode("hierarchy", "", "", "", "", False, True, False, False, False, (0, 0, 0, 0))
    root.children = [build(c) for c in root_el if c.tag == "node"]
    return root


# system windows that show up in every dump (status bar, nav bar, keyboard)
SYSTEM_PACKAGES = ("com.android.systemui", "com.google.android.inputmethod.latin",
                   "com.android.inputmethod.latin")


def screen_fingerprint(root: UiNode, package: str = "") -> str:
    """Stable id of a screen: package + structure of interactive elements
    (ignores changing text such as clocks, counters, typed input)."""
    parts = []
    for n in root.walk():
        if package and n.package != package:
            continue                      # ignore status bar / keyboard / other windows
        if n.clickable or n.is_edit or n.scrollable:
            parts.append(f"{n.package}|{n.cls}|{n.res_id}")
    return hashlib.sha1("\n".join(sorted(parts)).encode()).hexdigest()[:16]


class ExplorationStopped(Exception):
    """Raised inside explore() when should_stop() says the user cancelled."""


class UiDriver:
    def __init__(self, adb: Adb, scope: Optional[ScopeFilter] = None, *,
                 settle: float = 0.8, sleep: Callable[[float], None] = time.sleep,
                 vision_locator: Optional[Callable[[bytes, str], Optional[tuple[int, int]]]] = None,
                 verbose: bool = False,
                 on_event: Optional[Callable[[dict], None]] = None,
                 should_stop: Optional[Callable[[], bool]] = None):
        self.verbose = verbose
        self.on_event = on_event          # live progress hook (used by the demo server)
        self.should_stop = should_stop    # lets a caller cancel a run between taps
        self.adb = adb
        self.scope = scope
        self.settle = settle
        self._sleep = sleep
        self.vision_locator = vision_locator

    def _log(self, msg: str) -> None:
        if self.verbose:
            print("[driver]", msg, flush=True)

    def _emit(self, **event) -> None:
        if self.on_event:
            self.on_event(event)

    # ---- observe ----
    def snapshot(self) -> UiNode:
        return parse_hierarchy(self.adb.dump_ui())

    def find(self, root: UiNode, *, text: str = None, res_id: str = None,
             desc: str = None, contains: bool = True, only_clickable: bool = False
             ) -> Optional[UiNode]:
        def ok(have: str, want: str) -> bool:
            have, want = have.lower(), want.lower()
            return want in have if contains else have == want
        for n in root.walk():
            if only_clickable and not n.clickable:
                continue
            if text is not None and n.text and ok(n.text, text):
                return n
            if res_id is not None and n.res_id and ok(n.res_id, res_id):
                return n
            if desc is not None and n.desc and ok(n.desc, desc):
                return n
        return None

    def edit_fields(self, root: UiNode) -> list[UiNode]:
        return [n for n in root.walk() if n.is_edit and n.enabled]

    # ---- act ----
    def tap_node(self, node: UiNode) -> None:
        self.adb.tap(*node.center)
        self._sleep(self.settle)

    def tap_text(self, text: str) -> bool:
        root = self.snapshot()
        n = self.find(root, text=text) or self.find(root, desc=text)
        if n is None:
            return self._vision_tap(text)
        self.tap_node(n)
        return True

    def _vision_tap(self, target: str) -> bool:
        """Fallback when the element is not in the UIAutomator tree."""
        if self.vision_locator is None:
            return False
        import tempfile, os
        path = os.path.join(tempfile.gettempdir(), "m3_screen.png")
        self.adb.screenshot(path)
        with open(path, "rb") as f:
            xy = self.vision_locator(f.read(), target)
        if xy is None:
            return False
        self.adb.tap(*xy)
        self._sleep(self.settle)
        return True

    def _vision_targets(self, package: str) -> list[UiNode]:
        """Pseudo-nodes from the vision locator, for screens whose tree has nothing to tap."""
        lister = getattr(self.vision_locator, "list_targets", None)
        if lister is None:
            return []
        import tempfile, os
        path = os.path.join(tempfile.gettempdir(), "m3_screen.png")
        self.adb.screenshot(path)
        with open(path, "rb") as f:
            found = lister(f.read())
        out = []
        for label, x, y in found:
            if any(h in label.lower() for h in DANGEROUS_HINTS):
                continue
            out.append(UiNode(cls="vision", text=label, desc="", res_id="", package=package,
                              clickable=True, enabled=True, focusable=False, password=False,
                              scrollable=False, bounds=(x - 40, y - 40, x + 40, y + 40)))
        self._log(f"vision proposed {len(out)} targets")
        return out

    def type_into(self, node: UiNode, value: str) -> None:
        self.adb.tap(*node.center)
        self._sleep(0.3)
        if node.text and not node.password:
            self.adb.clear_field(len(node.text) + 2)
        self.adb.text(value)

    # ---- permission popups ----
    def _is_old_sdk_dialog(self, root: UiNode) -> bool:
        texts = " ".join(n.text.lower() for n in root.walk() if n.text)
        return any(h in texts for h in OLD_SDK_HINTS)

    def _is_anr_dialog(self, root: UiNode) -> bool:
        texts = " ".join(n.text.lower() for n in root.walk() if n.text)
        return any(h in texts for h in ANR_HINTS)

    def _is_permission_screen(self, root: UiNode) -> bool:
        if any(("permission" in n.package or "packageinstaller" in n.package) for n in root.walk()):
            return True
        texts = " ".join(n.text.lower() for n in root.walk() if n.text)
        return any(h in texts for h in PERMISSION_SCREEN_HINTS)

    def dismiss_permission_dialogs(self, max_rounds: int = 6) -> int:
        """Tap 'Allow'/'Continue' on runtime permission screens. Returns how many were handled."""
        handled = 0
        for _ in range(max_rounds):
            root = self.snapshot()
            target = None
            if self._is_old_sdk_dialog(root):
                target = self.find(root, text="ok", contains=False)
                if target is not None:
                    self._log("old-SDK compatibility dialog: tapping OK")
                    self.tap_node(target)
                    handled += 1
                    self._sleep(1.0)
                    continue
            if self._is_anr_dialog(root):
                # tap "Wait" (never "Close app"), then look at the screen again
                target = self.find(root, text="wait", contains=False)
                if target is not None:
                    self.tap_node(target)
                    handled += 1
                    self._sleep(1.0)
                    continue
            for rid in PERMISSION_BUTTON_IDS:
                target = self.find(root, res_id=rid, contains=False)
                if target:
                    break
            if target is None and self._is_permission_screen(root):
                for t in PERMISSION_TEXTS:
                    target = self.find(root, text=t, contains=False, only_clickable=True) \
                        or self.find(root, text=t, contains=False)
                    if target:
                        break
            if target is None:
                break
            self.tap_node(target)
            handled += 1
        return handled

    # ---- login ----
    def fill_login(self, username: str, password: str, submit: bool = True) -> bool:
        """Detects username/password fields and fills them. Returns True if a
        login form was found and filled."""
        root = self.snapshot()
        fields = self.edit_fields(root)
        if not fields:
            return False
        pw = next((f for f in fields if f.password), None) or next(
            (f for f in fields if any(h in (f.res_id + f.desc + f.text).lower() for h in PASS_FIELD_HINTS)), None)
        user = next((f for f in fields if f is not pw and any(
            h in (f.res_id + f.desc + f.text).lower() for h in USER_FIELD_HINTS)), None)
        if user is None:
            user = next((f for f in fields if f is not pw), None)
        if pw is None or user is None:
            return False
        self.type_into(user, username)
        self.type_into(pw, password)
        self.adb.key("KEYCODE_BACK")          # close the keyboard
        self._sleep(0.3)
        if submit:
            root = self.snapshot()
            btn = None
            for h in SUBMIT_HINTS:
                btn = self.find(root, text=h, only_clickable=True) or self.find(root, text=h)
                if btn:
                    break
            if btn is None:
                return True
            self.tap_node(btn)
        return True

    def app_package(self, root: UiNode) -> str:
        """Which app owns this screen. Android dumps include the status bar
        (com.android.systemui) and sometimes the keyboard, so do NOT trust the
        first package in the tree."""
        pkgs = [n.package for n in root.walk() if n.package]
        if self.scope and self.scope.app_package and self.scope.app_package in pkgs:
            return self.scope.app_package
        counts: dict[str, int] = {}
        for p in pkgs:
            if p not in SYSTEM_PACKAGES:
                counts[p] = counts.get(p, 0) + 1
        if counts:
            return max(counts, key=counts.get)
        return pkgs[0] if pkgs else ""

    # ---- exploration ----
    def clickable_targets(self, root: UiNode) -> list[UiNode]:
        out = []
        for n in root.walk():
            if not (n.clickable and n.enabled):
                continue
            if n.bounds[2] - n.bounds[0] < 20 or n.bounds[3] - n.bounds[1] < 20:
                continue
            if any(h in n.label.lower() for h in DANGEROUS_HINTS):
                continue
            if self.scope and n.package and not self.scope.package_in_scope(n.package):
                continue
            out.append(n)
        # top-to-bottom, left-to-right, so runs are repeatable
        return sorted(out, key=lambda n: (n.bounds[1], n.bounds[0]))

    def bring_app_to_front(self, tries: int = 3, wait: float = 6.0) -> bool:
        """Make sure the target app is the foreground app. Clears permission /
        ANR popups, and relaunches the app if it is not on screen (e.g. it was
        closed, crashed, or the launcher is showing)."""
        pkg = self.scope.app_package if self.scope else None
        for i in range(tries):
            self.dismiss_permission_dialogs()
            root = self.snapshot()
            now = self.app_package(root)
            self._log(f"foreground package = {now!r} (want {pkg!r}), try {i + 1}/{tries}")
            if not pkg or now == pkg:
                return True
            self._log(f"relaunching {pkg}")
            try:
                self.adb.launch(pkg)
            except Exception as e:                      # launch refused / app missing
                self._log(f"launch failed: {e}")
            self._sleep(wait)
        self.dismiss_permission_dialogs()
        root = self.snapshot()
        return not pkg or self.app_package(root) == pkg

    def explore(self, *, max_screens: int = 30, max_taps_per_screen: int = 12,
                max_depth: int = 6, entry_points=None) -> dict:
        """Depth-limited exploration: tap each target, record the new screen,
        go back. Returns a screen graph:
            {"screens": {fp: {...}}, "edges": [(from_fp, label, to_fp), ...]}
        This is the raw material the PTG planner (Member 2) can consume later,
        but it is produced from the device only.
        """
        screens: dict[str, dict] = {}
        edges: list[tuple[str, str, str]] = []
        self._max_screens = max_screens

        def current() -> tuple[str, UiNode]:
            root = self.snapshot()
            return screen_fingerprint(root, self.app_package(root)), root

        path: list[str] = []            # fingerprints of the screens we came through

        def go_back_to(fp: str, tries: int = 3) -> bool:
            """Get back to `fp` using Back. The first Back may only close the
            soft keyboard, and some screens finish() themselves, so Back can
            land on an ancestor instead. In that case return False without
            pressing more (an extra Back would leave the app)."""
            now, _ = current()
            if now == fp:
                return True
            if now in path:
                return False                    # already unwound to an ancestor
            for i in range(tries):
                self.adb.back()
                self._sleep(self.settle)
                now, root = current()
                if now == fp:
                    return True
                if now in path:
                    self._log(f"Back landed on ancestor {now}; unwinding")
                    return False
                pkg = self.app_package(root)
                if self.scope and not self.scope.package_in_scope(pkg):
                    self._log(f"Back left the app ({pkg!r}); relaunching")
                    self.bring_app_to_front()
                    now, _ = current()
                    return now == fp
                self._log(f"after Back #{i + 1} still on {now}, wanted {fp}")
            return False

        def visit(depth: int) -> None:
            fp, root = current()
            if fp in screens or len(screens) >= max_screens:
                return
            pkg = self.app_package(root)
            self._log(f"depth {depth}: screen {fp} package={pkg!r}")
            if self.scope and not self.scope.package_in_scope(pkg):
                if self.dismiss_permission_dialogs():
                    return visit(depth)         # it was a system permission screen
                self._log(f"out of scope ({pkg!r}); going back")
                if depth == 0:
                    return                      # nothing to go back to; bring_app_to_front handles this
                self.adb.back()                 # wandered out of the app: return
                self._sleep(self.settle)
                return
            targets = self.clickable_targets(root)
            if not targets:
                targets = self._vision_targets(pkg)
            screens[fp] = {"package": pkg, "depth": depth,
                           "labels": [t.label for t in targets],
                           "edit_fields": [f.res_id or f.desc for f in self.edit_fields(root)]}
            self._emit(type="screen", id=fp, **screens[fp])
            if depth >= max_depth:
                return
            path.append(fp)
            try:
                for t in targets[:max_taps_per_screen]:
                    if len(screens) >= max_screens:
                        return
                    if self.should_stop and self.should_stop():
                        raise ExplorationStopped()
                    self._emit(type="tap", **{"from": fp}, label=t.label)
                    self.tap_node(t)
                    self.dismiss_permission_dialogs(1)
                    new_fp, _ = current()
                    if new_fp != fp:
                        edges.append((fp, t.label, new_fp))
                        self._emit(type="edge", **{"from": fp}, label=t.label, to=new_fp)
                        visit(depth + 1)
                        if not go_back_to(fp):     # lost: stop this branch
                            self._log(f"could not return to {fp}; stopping this branch")
                            return
            finally:
                path.pop()

        self.bring_app_to_front()
        visit(0)
        report: list[dict] = []
        if entry_points and screens:
            self._open_by_intent(entry_points, screens, edges, visit, current, report)
        edges = [e for e in edges if e[2] in screens]   # drop edges into out-of-scope screens
        graph = {"screens": screens, "edges": edges}
        if entry_points:
            graph["entry_points"] = report
        return graph

    # ---- screens that taps cannot reach ----
    def _open_by_intent(self, entry_points, screens, edges, visit, current, report) -> None:
        """Open every screen the app lets other apps start (exported activities, deep links) straight
        from the shell, then explore from there like any other screen. These are the screens a
        tap-only walk misses. A screen found this way is recorded as an edge from the main screen
        labelled "intent: ..." / "deeplink: ...", so the graph says how it was reached.

        Many exported activities have no screen at all (they act on the intent's extras and finish).
        They are still a way into the app from outside, so every one is written to `report` with
        what happened: new_screen / known_screen / no_screen / outside_app / failed."""
        pkg = self.scope.app_package if self.scope else None
        if not pkg:
            return
        source = next(iter(screens))                     # the first screen found = the app's main screen

        def note(label, args, result, **extra):
            report.append({"entry": label, "args": args, "result": result, **extra})
            self._log(f"  -> {result}")
            self._emit(type="entry", label=label, result=result)

        for label, args in entry_points:
            if self.should_stop and self.should_stop():
                raise ExplorationStopped()
            if len(screens) >= self._max_screens:
                break
            self._log(f"opening by {label}")
            self.adb.force_stop(pkg)                     # clean start so one screen's state cannot leak
            res = self.adb.run("shell", "am", "start", *[shlex.quote(a) for a in args], check=False)
            out = res.text
            if res.returncode != 0 or any(b in out for b in ("Error:", "Exception", "Permission Denial")):
                note(label, args, "failed", detail=out.strip()[:160])
                continue
            self._sleep(max(self.settle * 2, 1.5))
            self.dismiss_permission_dialogs(2)
            fp, root = current()
            inside = not self.scope or self.scope.package_in_scope(self.app_package(root))
            if not inside:
                # finished at once (home screen came back) or opened another app
                note(label, args, "no_screen" if "launcher" in self.app_package(root) else "outside_app")
                continue
            new_screen = fp not in screens
            visit(1)
            if fp not in screens:
                note(label, args, "outside_app")
                continue
            if new_screen:
                screens[fp]["entry"] = label
            if fp != source:                             # an edge from the main screen to itself says nothing
                edges.append((source, label, fp))
                self._emit(type="edge", **{"from": source}, label=label, to=fp)
            note(label, args, "new_screen" if new_screen else "known_screen", screen=fp)
