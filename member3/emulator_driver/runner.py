"""One full exploration run, shared by the CLI and the live demo server."""
from __future__ import annotations

import json
import time
import zipfile
from typing import Callable, Optional

from .axml import entry_points
from .emulator import Emulator
from .scope import ScopeFilter
from .ui import ExplorationStopped, UiDriver
from .vision import make_locator


def _entry_points(apk: str, package: str):
    """Exported activities and deep links read from the APK's manifest (none if it can't be read)."""
    try:
        with zipfile.ZipFile(apk) as z:
            return entry_points(z.read("AndroidManifest.xml"), package)
    except (OSError, KeyError, zipfile.BadZipFile):
        return []


def run_exploration(*, avd: str, apk: str, package: str, user: str = None,
                    password: str = None, scope_path: str = None,
                    headless: bool = False, vision: str = None,
                    out: str = None, verbose: bool = False,
                    on_event: Optional[Callable[[dict], None]] = None,
                    should_stop: Optional[Callable[[], bool]] = None,
                    attach: bool = False, open_by_intent: bool = True,
                    emulator_factory=Emulator, settle_after_launch: float = 8) -> dict:
    """Boot the AVD, install + clean-start the app, log in, explore, stop the AVD.
    Returns the screen graph. `on_event` receives progress dicts as they happen.

    attach=True uses an emulator that is already running (for example the one a
    CI job started): it is neither booted nor stopped here."""
    def emit(**e):
        if on_event:
            on_event(e)

    scope = ScopeFilter.from_yaml(scope_path) if scope_path else ScopeFilter(app_package=package)
    scope.app_package = scope.app_package or package
    emu = emulator_factory(avd)
    try:
        if attach:
            emit(type="status", state="attached", msg="Using the emulator that is already running")
        else:
            emit(type="status", state="booting", msg=f"Starting emulator {avd}")
            emu.start(headless=headless)
        emit(type="status", state="installing", msg="Installing the app and clearing its data")
        emu.install_and_launch(apk, package)
        emu.reset_app(package)              # clean start, so runs are comparable
        emu.adb.launch(package)
        time.sleep(settle_after_launch)     # let the first screen and any dialogs appear
        ui = UiDriver(emu.adb, scope, verbose=verbose, on_event=on_event,
                      should_stop=should_stop,
                      vision_locator=make_locator(vision) if vision else None)
        ui.dismiss_permission_dialogs()
        if user and password:
            emit(type="status", state="login", msg="Filling the login form")
            ui.fill_login(user, password)
        emit(type="status", state="exploring", msg="Exploring screens")
        try:
            graph = ui.explore(entry_points=_entry_points(apk, package) if open_by_intent else None)
        except ExplorationStopped:
            emit(type="status", state="stopped", msg="Stopped by user")
            return {"screens": {}, "edges": [], "stopped": True}
        if out:
            with open(out, "w", encoding="utf-8") as fh:
                json.dump(graph, fh, indent=2)
        emit(type="done", screens=len(graph["screens"]), edges=len(graph["edges"]))
        return graph
    finally:
        if not attach:
            emit(type="status", state="shutdown", msg="Stopping emulator")
            emu.stop()
