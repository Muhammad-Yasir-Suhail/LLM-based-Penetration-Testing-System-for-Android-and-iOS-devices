"""Command line entry point:  python -m emulator_driver <command> ..."""
from __future__ import annotations

import argparse
import json
import sys
import time

from .adb import Adb
from .emulator import Emulator
from .scope import ScopeFilter
from .ui import UiDriver
from .vision import make_locator


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="emulator_driver")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("run", help="boot AVD, install APK, log in, explore screens")
    s.add_argument("--avd", required=True)
    s.add_argument("--apk", required=True)
    s.add_argument("--package", required=True)
    s.add_argument("--user")
    s.add_argument("--password")
    s.add_argument("--scope", default=None, help="path to scope.yaml")
    s.add_argument("--headless", action="store_true")
    s.add_argument("--out", default="screen_graph.json")
    s.add_argument("--vision", default=None, help="vision fallback: 'ocr' or 'ollama[:model]'")
    s.add_argument("--verbose", action="store_true", help="log every driver decision")

    f = sub.add_parser("scope-check", help="check hosts against scope.yaml")
    f.add_argument("--scope", required=True)
    f.add_argument("hosts", nargs="+")

    v = sub.add_parser("vision-test", help="screenshot the device and show what the vision backend finds")
    v.add_argument("--vision", required=True, help="'ocr' or 'ollama[:model]'")
    v.add_argument("--find", help="text to locate; omit to list all targets")
    v.add_argument("--tap", action="store_true", help="also tap the found point")

    a = p.parse_args(argv)
    if a.cmd == "vision-test":
        import os, tempfile
        adb = Adb()
        loc = make_locator(a.vision)
        path = os.path.join(tempfile.gettempdir(), "m3_vision_test.png")
        adb.screenshot(path)
        png = open(path, "rb").read()
        if a.find:
            xy = loc(png, a.find)
            print(f"{a.find!r} ->", xy)
            if xy and a.tap:
                adb.tap(*xy)
        else:
            for label, x, y in loc.list_targets(png):
                print(f"{x:5d} {y:5d}  {label}")
        return 0

    if a.cmd == "scope-check":
        sc = ScopeFilter.from_yaml(a.scope)
        for h in a.hosts:
            print(("IN   " if sc.host_in_scope(h) else "DROP ") + h)
        return 0

    scope = ScopeFilter.from_yaml(a.scope) if a.scope else ScopeFilter(app_package=a.package)
    scope.app_package = scope.app_package or a.package
    emu = Emulator(a.avd)
    emu.start(headless=a.headless)
    try:
        emu.install_and_launch(a.apk, a.package)
        emu.reset_app(a.package)            # clean start, so runs are comparable
        emu.adb.launch(a.package)
        time.sleep(8)                       # let the first screen and any dialogs appear
        ui = UiDriver(emu.adb, scope, verbose=a.verbose,
                      vision_locator=make_locator(a.vision) if a.vision else None)
        ui.dismiss_permission_dialogs()
        if a.user and a.password:
            ui.fill_login(a.user, a.password)
        graph = ui.explore()
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(graph, fh, indent=2)
        print(f"screens: {len(graph['screens'])}, edges: {len(graph['edges'])} -> {a.out}")
    finally:
        emu.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())