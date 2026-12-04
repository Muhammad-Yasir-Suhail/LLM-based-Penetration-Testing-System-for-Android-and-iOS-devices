"""Thin, testable wrapper around the `adb` command line tool.

All device access goes through a *transport* (a callable). The default
transport runs the real `adb` binary with subprocess; tests plug in a fake
transport so no emulator is needed to unit test the logic.
"""
from __future__ import annotations

import shutil
import subprocess
import time
from dataclasses import dataclass
from typing import Callable, Optional, Sequence


class AdbError(RuntimeError):
    """Raised when an adb command fails or times out."""


@dataclass
class Result:
    returncode: int
    stdout: bytes
    stderr: bytes

    @property
    def text(self) -> str:
        return self.stdout.decode("utf-8", errors="replace")


# transport(args, timeout) -> Result
Transport = Callable[[Sequence[str], float], Result]


class SubprocessTransport:
    """Runs the real adb binary."""

    def __init__(self, adb_path: Optional[str] = None):
        self.adb_path = adb_path or shutil.which("adb") or "adb"

    def __call__(self, args: Sequence[str], timeout: float) -> Result:
        try:
            p = subprocess.run([self.adb_path, *args], capture_output=True,
                               timeout=timeout)
        except FileNotFoundError as e:
            raise AdbError("adb not found. Install Android platform-tools "
                           "and add them to PATH.") from e
        except subprocess.TimeoutExpired as e:
            raise AdbError(f"adb {' '.join(args)} timed out after {timeout}s") from e
        return Result(p.returncode, p.stdout, p.stderr)


class Adb:
    def __init__(self, serial: Optional[str] = None,
                 transport: Optional[Transport] = None,
                 sleep: Callable[[float], None] = time.sleep):
        self.serial = serial
        self.transport = transport or SubprocessTransport()
        self._sleep = sleep

    # ---- core ----
    def _base(self) -> list[str]:
        return ["-s", self.serial] if self.serial else []

    def run(self, *args: str, timeout: float = 30, check: bool = True) -> Result:
        res = self.transport([*self._base(), *args], timeout)
        if check and res.returncode != 0:
            err = res.stderr.decode("utf-8", errors="replace").strip()
            raise AdbError(f"adb {' '.join(args)} failed ({res.returncode}): {err or res.text.strip()}")
        return res

    def shell(self, *cmd: str, timeout: float = 30, check: bool = True) -> str:
        return self.run("shell", *cmd, timeout=timeout, check=check).text

    # ---- devices ----
    def devices(self) -> list[tuple[str, str]]:
        out = self.transport(["devices"], 15).stdout.decode(errors="replace")
        rows = []
        for line in out.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2:
                rows.append((parts[0], parts[1]))
        return rows

    def is_boot_completed(self) -> bool:
        res = self.run("shell", "getprop", "sys.boot_completed", check=False)
        return res.returncode == 0 and res.text.strip() == "1"

    # ---- apps ----
    def install(self, apk_path: str, *, grant_permissions: bool = True,
                replace: bool = True, bypass_low_target_sdk: bool = False) -> None:
        def attempt(bypass: bool) -> str:
            args = ["install"]
            if replace:
                args.append("-r")
            if grant_permissions:
                args.append("-g")
            if bypass:
                args.append("--bypass-low-target-sdk-block")
            args.append(apk_path)
            res = self.run(*args, timeout=180, check=False)
            return res.text + res.stderr.decode("utf-8", errors="replace")

        out = attempt(bypass_low_target_sdk)
        if "DEPRECATED_SDK_VERSION" in out and not bypass_low_target_sdk:
            # old test apps (e.g. InsecureBankv2 targets SDK 22) are refused by
            # new Android versions; this flag is the documented way around it
            out = attempt(True)
        if "Success" not in out:
            raise AdbError(f"install did not report Success: {out.strip()}")

    def uninstall(self, package: str) -> None:
        self.run("uninstall", package, check=False)

    def launch(self, package: str) -> None:
        # monkey launches the main LAUNCHER activity without needing its name
        res = self.run("shell", "monkey", "-p", package, "-c",
                       "android.intent.category.LAUNCHER", "1", check=False)
        if "No activities found" in res.text or res.returncode != 0:
            raise AdbError(f"could not launch {package}: {res.text.strip()}")

    def force_stop(self, package: str) -> None:
        self.run("shell", "am", "force-stop", package, check=False)

    def clear_data(self, package: str) -> None:
        self.run("shell", "pm", "clear", package, check=False)

    def grant(self, package: str, permission: str) -> None:
        self.run("shell", "pm", "grant", package, permission, check=False)

    def current_package(self) -> str:
        """Package of the app that currently has window focus ('' if unknown)."""
        out = self.shell("dumpsys", "window", check=False)
        for line in out.splitlines():
            if "mCurrentFocus" in line or "mFocusedApp" in line:
                token = line.split()[-1].strip("}")
                if "/" in token:
                    return token.split("/")[0]
        return ""

    # ---- input ----
    def tap(self, x: int, y: int) -> None:
        self.shell("input", "tap", str(int(x)), str(int(y)))

    def swipe(self, x1: int, y1: int, x2: int, y2: int, ms: int = 300) -> None:
        self.shell("input", "swipe", *(str(int(v)) for v in (x1, y1, x2, y2, ms)))

    def key(self, keycode: str) -> None:
        self.shell("input", "keyevent", keycode)

    def back(self) -> None:
        self.key("KEYCODE_BACK")

    def text(self, value: str) -> None:
        """Type text into the focused field. adb needs spaces as %s and
        shell metacharacters escaped."""
        safe = []
        for ch in value:
            if ch == " ":
                safe.append("%s")
            elif ch in "\\'\"&|<>()$`;*?[]{}~#!^":
                safe.append("\\" + ch)
            else:
                safe.append(ch)
        self.shell("input", "text", "".join(safe))

    def clear_field(self, max_chars: int = 40) -> None:
        self.key("KEYCODE_MOVE_END")
        for _ in range(max_chars):
            self.key("KEYCODE_DEL")

    # ---- observation ----
    def screenshot(self, dest: str) -> str:
        res = self.run("exec-out", "screencap", "-p", timeout=30)
        with open(dest, "wb") as f:
            f.write(res.stdout)
        return dest

    def dump_ui(self, attempts: int = 8, delay: float = 1.5) -> str:
        """Return the current UIAutomator hierarchy XML.

        Android sometimes answers "null root node" while an app is launching or
        a screen is transitioning, so this retries a few times before failing.
        """
        last = ""
        for i in range(attempts):
            res = self.run("exec-out", "uiautomator", "dump", "/dev/tty",
                           timeout=30, check=False)
            text = res.text
            start = text.find("<?xml")
            if start == -1:
                start = text.find("<hierarchy")
            end = text.rfind("</hierarchy>")
            if start != -1 and end != -1:
                return text[start:end + len("</hierarchy>")]
            last = text[:200] or res.stderr.decode("utf-8", errors="replace")[:200]
            if i < attempts - 1:
                self._sleep(delay)
        raise AdbError(f"uiautomator dump returned no hierarchy after {attempts} tries: {last}")

    def screen_size(self) -> tuple[int, int]:
        out = self.shell("wm", "size")
        for line in out.splitlines():
            if "Physical size" in line or "Override size" in line:
                w, h = line.split(":")[-1].strip().split("x")
                return int(w), int(h)
        raise AdbError("could not read screen size: " + out)

    # ---- proxy (used later by Member 2's interception work) ----
    def set_proxy(self, host_port: str) -> None:
        self.shell("settings", "put", "global", "http_proxy", host_port)

    def clear_proxy(self) -> None:
        self.shell("settings", "put", "global", "http_proxy", ":0")