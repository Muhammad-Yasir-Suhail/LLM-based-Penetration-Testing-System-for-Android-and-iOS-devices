"""Apps the live demo can run, kept in a small folder next to live_server.py.

The website can ADD an app (upload an APK, give its package and optional login)
and then pick which registered app to run. It can never name a file path or a
command: it only chooses an id from this registry, and every field is validated
here before it is stored.
"""
from __future__ import annotations

import json
import mmap
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Optional

from emulator_driver.axml import package_from_manifest

PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")
MAX_APK_BYTES = 300 * 1024 * 1024
MAX_FIELD = 64


class AppError(ValueError):
    """A problem with what the user sent (shown to them as-is)."""


def _clean(value: Optional[str], what: str, required: bool = False) -> Optional[str]:
    value = (value or "").strip()
    if not value:
        if required:
            raise AppError(f"{what} is required")
        return None
    if len(value) > MAX_FIELD:
        raise AppError(f"{what} is too long (max {MAX_FIELD} characters)")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise AppError(f"{what} has invalid characters")
    return value


def find_aapt() -> Optional[str]:
    """aapt2/aapt from PATH or the Android SDK build-tools, if present."""
    for name in ("aapt2", "aapt"):
        path = shutil.which(name)
        if path:
            return path
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        root = os.environ.get(env)
        if not root:
            continue
        for exe in ("aapt2.exe", "aapt.exe", "aapt2", "aapt"):
            found = sorted(Path(root, "build-tools").glob(f"*/{exe}"), reverse=True)
            if found:
                return str(found[0])
    return None


def detect_package(apk_path: str, aapt: Optional[str] = None) -> Optional[str]:
    """Package name of an APK. Reads the manifest directly, so no Android tools are needed.
    aapt is only a second opinion if the manifest could not be parsed."""
    try:
        with zipfile.ZipFile(apk_path) as z:
            found = package_from_manifest(z.read("AndroidManifest.xml"))
        if found:
            return found
    except (OSError, KeyError, zipfile.BadZipFile):
        pass
    aapt = aapt or find_aapt()
    if not aapt:
        return None
    try:
        out = subprocess.run([aapt, "dump", "badging", apk_path], capture_output=True,
                             text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"package: name='([^']+)'", out)
    return m.group(1) if m and PACKAGE_RE.match(m.group(1)) else None


def check_apk(path: str) -> None:
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
    except zipfile.BadZipFile:
        raise AppError("this file is not an APK (not a valid zip archive)")
    if "AndroidManifest.xml" not in names:
        raise AppError("this archive has no AndroidManifest.xml, so it is not an APK")


def is_signed(apk_path: str) -> bool:
    """True if the APK carries a signature (old-style META-INF signature or an APK Signing Block)."""
    with zipfile.ZipFile(apk_path) as z:
        for n in z.namelist():
            u = n.upper()
            if u.startswith("META-INF/") and u.endswith((".RSA", ".DSA", ".EC")):
                return True
    with open(apk_path, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        return mm.find(b"APK Sig Block 42") != -1


def _sdk_roots() -> list[Path]:
    """Android SDK folders we can find: env vars, the folder adb/emulator live in, usual defaults."""
    roots: list[Path] = []
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(env):
            roots.append(Path(os.environ[env]))
    for exe in ("adb", "emulator"):
        found = shutil.which(exe)
        if found:
            roots.append(Path(found).resolve().parent.parent)   # <sdk>/platform-tools/adb
    home = Path.home()
    for d in (os.environ.get("LOCALAPPDATA", ""), ):
        if d:
            roots.append(Path(d) / "Android" / "Sdk")
    roots += [home / "Android" / "Sdk", home / "Library" / "Android" / "sdk"]
    seen, out = set(), []
    for r in roots:
        if str(r) not in seen and r.is_dir():
            seen.add(str(r))
            out.append(r)
    return out


def _version_key(p: Path):
    return [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", p.parent.parent.name)]


def find_apksigner_jar(roots=None) -> Optional[Path]:
    jars = []
    for root in roots if roots is not None else _sdk_roots():
        jars += list(Path(root, "build-tools").glob("*/lib/apksigner.jar"))
    return max(jars, key=_version_key) if jars else None


def find_java(roots=None) -> Optional[Path]:
    exe = "java.exe" if os.name == "nt" else "java"
    cands = []
    if os.environ.get("JAVA_HOME"):
        cands.append(Path(os.environ["JAVA_HOME"]) / "bin" / exe)
    found = shutil.which("java")
    if found:
        cands.append(Path(found))
    for root in roots if roots is not None else _sdk_roots():
        for sub in ("OpenJDK", "jbr", "jre"):                  # Unity / Android Studio ship their own Java
            cands.append(Path(root).parent / sub / "bin" / exe)
    return next((c for c in cands if c.is_file()), None)


def sign_apk(apk_path: str, keys_dir, run=subprocess.run, roots=None) -> None:
    """Sign an APK in place with a local test key (made once, kept in keys_dir)."""
    roots = roots if roots is not None else _sdk_roots()
    jar, java = find_apksigner_jar(roots), find_java(roots)
    if not jar or not java:
        raise AppError("this APK is not signed, and no Android build-tools + Java were found to sign it. "
                       "Sign it with apksigner, or use an APK that is already signed")
    ks = Path(keys_dir) / "test.keystore"
    if not ks.exists():
        keytool = java.with_name("keytool.exe" if os.name == "nt" else "keytool")
        r = run([str(keytool), "-genkeypair", "-keystore", str(ks), "-alias", "vulnscope",
                 "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
                 "-storepass", "android", "-keypass", "android", "-dname", "CN=VulnScope Test"],
                capture_output=True, text=True, timeout=120)
        if r.returncode != 0 or not ks.exists():
            raise AppError("could not create a test signing key: " + (r.stderr or r.stdout or "")[-200:])
    r = run([str(java), "-jar", str(jar), "sign", "--ks", str(ks), "--ks-pass", "pass:android",
             "--key-pass", "pass:android", str(apk_path)], capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise AppError("could not sign this APK: " + (r.stderr or r.stdout or "")[-200:].strip())



class AppStore:
    def __init__(self, folder: str, detect=detect_package, sign=sign_apk):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        gi = self.folder / ".gitignore"
        if not gi.exists():                       # uploaded APKs and logins stay out of git
            gi.write_text("*\n", encoding="utf-8")
        self._file = self.folder / "apps.json"
        self._lock = threading.Lock()
        self._detect = detect
        self._sign = sign
        self._builtin: dict[str, dict] = {}

    # -- storage ---------------------------------------------------------
    def _load(self) -> list[dict]:
        if not self._file.exists():
            return []
        try:
            return json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _save(self, apps: list[dict]) -> None:
        tmp = self._file.with_suffix(".tmp")
        tmp.write_text(json.dumps(apps, indent=2), encoding="utf-8")
        tmp.replace(self._file)

    # -- the app given on the command line (cannot be deleted) -----------------
    def add_builtin(self, apk: str, package: str, user: str = None, password: str = None,
                    name: str = None) -> dict:
        app = {"id": "builtin", "name": name or package, "package": package, "apk": apk,
               "user": user, "password": password, "builtin": True}
        self._builtin = {"builtin": app}
        return app

    # -- public API -------------------------------------------------------------
    def list(self) -> list[dict]:
        """Apps for the browser. Passwords are never sent back."""
        with self._lock:
            apps = list(self._builtin.values()) + self._load()
        return [{"id": a["id"], "name": a["name"], "package": a["package"],
                 "has_login": bool(a.get("user") and a.get("password")),
                 "builtin": bool(a.get("builtin"))} for a in apps]

    def get(self, app_id: str) -> Optional[dict]:
        with self._lock:
            if app_id in self._builtin:
                return dict(self._builtin[app_id])
            for a in self._load():
                if a["id"] == app_id:
                    return dict(a)
        return None

    def add_from_stream(self, stream, length: int, *, name: str, package: str = None,
                        user: str = None, password: str = None) -> dict:
        if length <= 0:
            raise AppError("no APK file was sent")
        if length > MAX_APK_BYTES:
            raise AppError(f"the APK is larger than {MAX_APK_BYTES // (1024 * 1024)} MB")
        name = _clean(name, "name", required=True)
        package = _clean(package, "package")
        user = _clean(user, "username")
        password = _clean(password, "password")
        if bool(user) != bool(password):
            raise AppError("give both username and password, or neither")
        if package and not PACKAGE_RE.match(package):
            raise AppError("package name looks wrong (example: com.example.app)")

        app_id = uuid.uuid4().hex[:10]
        dest = self.folder / f"{app_id}.apk"
        left = length
        try:
            with open(dest, "wb") as fh:
                while left > 0:
                    chunk = stream.read(min(1 << 20, left))
                    if not chunk:
                        break
                    fh.write(chunk)
                    left -= len(chunk)
            if left > 0:
                raise AppError("upload was cut off, please try again")
            check_apk(str(dest))
            self._sign_if_needed(str(dest))
            if not package:
                package = self._detect(str(dest))
                if not package:
                    raise AppError("could not read the package name from the APK; type it in the Package box")
        except Exception:
            dest.unlink(missing_ok=True)
            raise
        app = {"id": app_id, "name": name, "package": package, "apk": str(dest),
               "user": user, "password": password, "added": int(time.time())}
        with self._lock:
            apps = self._load()
            apps.append(app)
            self._save(apps)
        return {"id": app_id, "name": name, "package": package,
                "has_login": bool(user and password), "builtin": False}

    def _sign_if_needed(self, path: str) -> None:
        if not is_signed(path):
            self._sign(path, str(self.folder))

    def ensure_signed(self, app_id: str) -> None:
        """Before a run: sign the stored copy if it is unsigned (the app given on the command line is left alone)."""
        if app_id in self._builtin:
            return
        app = self.get(app_id)
        if app:
            self._sign_if_needed(app["apk"])

    def delete(self, app_id: str) -> bool:
        if app_id in self._builtin:
            raise AppError("the app given on the command line cannot be removed here")
        with self._lock:
            apps = self._load()
            keep = [a for a in apps if a["id"] != app_id]
            if len(keep) == len(apps):
                return False
            for a in apps:
                if a["id"] == app_id:
                    Path(a["apk"]).unlink(missing_ok=True)
            self._save(keep)
        return True
