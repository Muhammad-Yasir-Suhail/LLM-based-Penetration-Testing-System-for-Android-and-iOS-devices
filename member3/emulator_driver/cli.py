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
    s.add_argument("--verbose", action="store_true", help="log every driver decision")

    f = sub.add_parser("scope-check", help="check hosts against scope.yaml")
    f.add_argument("--scope", required=True)
    f.add_argument("hosts", nargs="+")

    a = p.parse_args(argv)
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
        ui = UiDriver(emu.adb, scope, verbose=a.verbose)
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