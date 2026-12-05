"""Command line entry point:  python -m emulator_driver <command> ..."""
from __future__ import annotations

import argparse
import json
import sys

from .adb import Adb
from .scope import ScopeFilter
from .runner import run_exploration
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

    graph = run_exploration(avd=a.avd, apk=a.apk, package=a.package, user=a.user,
                            password=a.password, scope_path=a.scope, headless=a.headless,
                            vision=a.vision, out=a.out, verbose=a.verbose)
    print(f"screens: {len(graph['screens'])}, edges: {len(graph['edges'])} -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
