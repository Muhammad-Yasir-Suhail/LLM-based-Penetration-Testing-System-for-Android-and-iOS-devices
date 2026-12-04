"""Android Virtual Device (AVD) lifecycle: start, wait for boot, snapshot, reset."""
from __future__ import annotations

import shutil
import subprocess
import time
from typing import Callable, Optional

from .adb import Adb, AdbError


class Emulator:
    def __init__(self, avd_name: str, *, port: int = 5554,
                 emulator_path: Optional[str] = None,
                 adb: Optional[Adb] = None,
                 popen: Callable = subprocess.Popen,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self.avd_name = avd_name
        self.port = port
        self.serial = f"emulator-{port}"
        self.emulator_path = emulator_path or shutil.which("emulator") or "emulator"
        self.adb = adb or Adb(serial=self.serial)
        self._popen = popen
        self._sleep = sleep
        self._clock = clock
        self.proc = None

    # ---- lifecycle ----
    def start(self, *, headless: bool = False, wipe_data: bool = False,
              snapshot: Optional[str] = None, writable_system: bool = False,
              boot_timeout: float = 240) -> None:
        cmd = [self.emulator_path, "-avd", self.avd_name, "-port", str(self.port),
               "-no-boot-anim", "-no-audio"]
        if headless:
            cmd += ["-no-window"]
        if wipe_data:
            cmd += ["-wipe-data"]
        if writable_system:
            cmd += ["-writable-system"]  # needed later to install a proxy CA cert
        if snapshot:
            cmd += ["-snapshot", snapshot]
        else:
            cmd += ["-no-snapshot-save"]
        self.proc = self._popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.wait_for_boot(boot_timeout)

    def wait_for_boot(self, timeout: float = 240) -> None:
        """Poll until Android reports boot completed.

        Uses many short checks instead of one long `adb wait-for-device`:
        after a snapshot load the adb link drops for a few seconds, and a long
        blocking call can hang or time out even though the emulator is fine.
        """
        deadline = self._clock() + timeout
        tries = 0
        while self._clock() < deadline:
            tries += 1
            try:
                state = self.adb.run("get-state", timeout=5, check=False).text.strip()
                if state == "device" and self.adb.is_boot_completed():
                    # let the launcher settle and disable animations (stable UI taps)
                    for key in ("window_animation_scale", "transition_animation_scale",
                                "animator_duration_scale"):
                        self.adb.shell("settings", "put", "global", key, "0", check=False)
                    return
                if state in ("offline", "unauthorized", "") and tries % 3 == 0:
                    # a dropped adb link after a snapshot load is revived by reconnecting
                    self.adb.transport(["reconnect", "offline"], 10)
            except AdbError:
                pass          # adb busy or link still coming back: keep polling
            self._sleep(2)
        raise AdbError(f"emulator {self.avd_name} did not finish booting in {timeout}s")

    def stop(self) -> None:
        self.adb.run("emu", "kill", check=False)
        if self.proc is not None:
            try:
                self.proc.wait(timeout=20)
            except Exception:
                self.proc.kill()
            self.proc = None

    # ---- snapshots / reset ----
    def save_snapshot(self, name: str = "clean") -> None:
        res = self.adb.run("emu", "avd", "snapshot", "save", name, timeout=120, check=False)
        if "OK" not in res.text:
            raise AdbError(f"snapshot save failed: {res.text.strip()}")

    def load_snapshot(self, name: str = "clean") -> None:
        res = self.adb.run("emu", "avd", "snapshot", "load", name, timeout=120, check=False)
        if "OK" not in res.text:
            raise AdbError(f"snapshot load failed: {res.text.strip()}")
        self.wait_for_boot(120)

    def reset_app(self, package: str) -> None:
        """Cheap per-test reset: stop the app and wipe its data."""
        self.adb.force_stop(package)
        self.adb.clear_data(package)

    # ---- app helpers ----
    def install_and_launch(self, apk_path: str, package: str) -> None:
        self.adb.install(apk_path)
        self.adb.launch(package)