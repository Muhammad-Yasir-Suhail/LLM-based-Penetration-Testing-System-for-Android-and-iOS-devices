import base64
import http.client
import io
import json
import threading
import time
import zipfile
from urllib.parse import quote

import pytest

import live_server
from app_store import AppError, AppStore, PACKAGE_RE


NO_SIGN = lambda path, keys_dir: None   # these tests use fake APKs, signing is tested separately


def make_apk(with_manifest=True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("classes.dex", b"dex")
        if with_manifest:
            z.writestr("AndroidManifest.xml", b"<manifest/>")
    return buf.getvalue()


def add(store, apk=None, **kw):
    apk = apk if apk is not None else make_apk()
    kw.setdefault("name", "Demo")
    kw.setdefault("package", "com.demo.app")
    return store.add_from_stream(io.BytesIO(apk), len(apk), **kw)


@pytest.fixture
def store(tmp_path):
    return AppStore(str(tmp_path / "apps"), detect=lambda p: None, sign=NO_SIGN)


# ---------- AppStore ----------
def test_add_list_get_delete_roundtrip(store):
    app = add(store, user="admin", password="pw")
    assert app["package"] == "com.demo.app" and app["has_login"] is True
    listed = store.list()
    assert [a["id"] for a in listed] == [app["id"]]
    assert "password" not in json.dumps(listed)             # logins never go back to the browser
    full = store.get(app["id"])
    assert full["password"] == "pw" and full["apk"].endswith(".apk")
    assert store.delete(app["id"]) is True
    assert store.list() == [] and store.delete(app["id"]) is False


def test_apps_survive_a_restart_and_apks_stay_out_of_git(tmp_path):
    first = AppStore(str(tmp_path / "a"), sign=NO_SIGN)
    app = add(first)
    again = AppStore(str(tmp_path / "a"), sign=NO_SIGN)
    assert [a["id"] for a in again.list()] == [app["id"]]
    assert (tmp_path / "a" / ".gitignore").read_text().strip() == "*"


def test_rejects_non_apk_and_missing_manifest(store):
    with pytest.raises(AppError, match="not an APK"):
        add(store, apk=b"this is plain text")
    with pytest.raises(AppError, match="AndroidManifest"):
        add(store, apk=make_apk(with_manifest=False))
    assert store.list() == []
    assert not [p for p in store.folder.iterdir() if p.suffix == ".apk"]   # nothing left behind


@pytest.mark.parametrize("bad", ["com", "com..x", "1abc.def", "com.demo; rm -rf /", "com.demo app", "../x.y"])
def test_package_name_is_validated(store, bad):
    with pytest.raises(AppError, match="package"):
        add(store, package=bad)
    assert not PACKAGE_RE.match(bad)


def test_package_is_auto_detected_or_the_user_is_asked(tmp_path):
    s = AppStore(str(tmp_path / "x"), detect=lambda p: "org.found.it", sign=NO_SIGN)
    assert add(s, package=None)["package"] == "org.found.it"
    s2 = AppStore(str(tmp_path / "y"), detect=lambda p: None, sign=NO_SIGN)
    with pytest.raises(AppError, match="Package box"):
        add(s2, package=None)


def test_login_needs_both_fields_and_clean_text(store):
    with pytest.raises(AppError, match="both username and password"):
        add(store, user="admin")
    with pytest.raises(AppError, match="too long"):
        add(store, name="x" * 200)
    with pytest.raises(AppError, match="invalid characters"):
        add(store, name="bad\nname")
    with pytest.raises(AppError, match="name is required"):
        add(store, name="  ")


def test_empty_and_truncated_uploads_are_refused(store):
    with pytest.raises(AppError, match="no APK"):
        store.add_from_stream(io.BytesIO(b""), 0, name="n", package="a.b")
    apk = make_apk()
    with pytest.raises(AppError, match="cut off"):
        store.add_from_stream(io.BytesIO(apk[:10]), len(apk), name="n", package="a.b")


def test_the_command_line_app_is_listed_but_cannot_be_deleted(store):
    store.add_builtin("AndroGoat.apk", "owasp.sat.agoat", name="AndroGoat")
    assert store.list()[0]["builtin"] is True
    with pytest.raises(AppError, match="command line"):
        store.delete("builtin")


# ---------- HTTP ----------
@pytest.fixture
def api(tmp_path):
    seen = {}
    gate = threading.Event()

    def fake_run(on_event, should_stop, **p):
        seen.update(p)
        on_event({"type": "status", "state": "exploring"})
        gate.wait(3)
        on_event({"type": "done", "screens": 0, "edges": 0})

    store = AppStore(str(tmp_path / "apps"), detect=lambda p: None, sign=NO_SIGN)
    mgr = live_server.RunManager(fake_run, {"avd": "AVD"})
    srv = live_server.serve(mgr, port=0, store=store)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1], store, mgr, seen, gate
    gate.set()
    srv.shutdown()


def call(port, method, path, body=None, headers=None, origin="http://localhost:3000"):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = dict(headers or {})
    if origin:
        h["Origin"] = origin
    c.request(method, path, body=body, headers=h)
    r = c.getresponse()
    data = r.read()
    return r.status, (json.loads(data) if data else {})


def upload(port, apk=None, **h):
    apk = apk if apk is not None else make_apk()
    headers = {"Content-Type": "application/vnd.android.package-archive",
               "X-App-Name": quote("My App"), "X-App-Package": "com.my.app"}
    headers.update({k.replace("_", "-"): v for k, v in h.items()})
    return call(port, "POST", "/apps", body=apk, headers=headers)


def test_upload_list_run_selected_app_and_delete(api):
    port, store, mgr, seen, gate = api
    code, app = upload(port, **{"X-App-User": "bob", "X-App-Pass": quote("p@ss w0rd")})
    assert code == 201 and app["package"] == "com.my.app" and app["has_login"]
    code, listing = call(port, "GET", "/apps")
    assert [a["name"] for a in listing["apps"]] == ["My App"]
    assert "p@ss" not in json.dumps(listing)

    code, r = call(port, "POST", "/run", body=json.dumps({"app_id": app["id"]}),
                   headers={"Content-Type": "application/json"})
    assert code == 200 and r["started"]
    time.sleep(0.3)
    assert seen["package"] == "com.my.app" and seen["user"] == "bob" and seen["password"] == "p@ss w0rd"
    assert seen["apk"].endswith(app["id"] + ".apk") and seen["avd"] == "AVD"

    code, _ = call(port, "DELETE", f"/apps/{app['id']}")
    assert code == 409                                       # cannot remove an app mid-run
    gate.set()
    time.sleep(0.4)
    code, r = call(port, "DELETE", f"/apps/{app['id']}")
    assert code == 200 and r["deleted"]
    assert call(port, "GET", "/apps")[1]["apps"] == []


def test_bad_upload_gives_a_readable_error_and_the_server_keeps_working(api):
    port = api[0]
    code, r = upload(port, apk=b"not an apk")
    assert code == 400 and "not an APK" in r["error"]
    code, r = upload(port, **{"X-App-Package": "bad pkg;"})
    assert code == 400 and "package" in r["error"]
    assert call(port, "GET", "/health")[0] == 200


def test_run_needs_a_registered_app_not_a_path(api):
    port = api[0]
    code, r = call(port, "POST", "/run", body=json.dumps({"app_id": "../../etc/passwd"}))
    assert code == 404 and not r["started"]
    code, r = call(port, "POST", "/run")                     # no default app and none chosen
    assert code == 400 and "choose an app" in r["error"]
    code, _ = call(port, "DELETE", "/apps/../../x")
    assert code == 404


def test_foreign_origins_cannot_add_list_or_delete_apps(api):
    port, store = api[0], api[1]
    bad = "https://evil.example.com"
    assert call(port, "GET", "/apps", origin=bad)[0] == 403
    assert call(port, "POST", "/apps", body=make_apk(), origin=bad,
                headers={"X-App-Name": "x", "X-App-Package": "a.b"})[0] == 403
    assert call(port, "DELETE", "/apps/builtin", origin=bad)[0] == 403
    assert store.list() == []


def test_default_app_from_the_command_line_still_runs_without_a_choice(tmp_path):
    seen = {}

    def fake_run(on_event, should_stop, **p):
        seen.update(p)
        on_event({"type": "done", "screens": 0, "edges": 0})

    store = AppStore(str(tmp_path / "a"), sign=NO_SIGN)
    store.add_builtin("AndroGoat.apk", "owasp.sat.agoat")
    mgr = live_server.RunManager(fake_run, {"avd": "AVD", "apk": "AndroGoat.apk", "package": "owasp.sat.agoat"})
    srv = live_server.serve(mgr, port=0, store=store)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        assert call(port, "POST", "/run")[0] == 200
        time.sleep(0.3)
        assert seen["package"] == "owasp.sat.agoat"
        listing = call(port, "GET", "/apps")[1]["apps"]
        assert listing[0]["builtin"] and listing[0]["package"] == "owasp.sat.agoat"
    finally:
        srv.shutdown()


def test_big_upload_with_a_wrong_package_still_shows_the_real_error(api):
    # Regression: the server used to answer before reading the body, so the browser saw a reset
    # connection ("could not reach the server") instead of "package name looks wrong".
    port = api[0]
    big = make_apk() + b"\0" * (8 * 1024 * 1024)
    code, r = upload(port, apk=big, **{"X-App-Package": "diva-beta"})
    assert code == 400 and "package" in r["error"]
    assert call(port, "GET", "/health")[0] == 200


# A real compiled AndroidManifest.xml (UTF-16 string pool) taken from a public sample APK.
REAL_MANIFEST = base64.b64decode(
    "AwAIAKQGAAABABwAgAMAABkAAAAAAAAAAAAAAIAAAAAAAAAAAAAAAA4AAAAcAAAAKAAAADQAAABMAAAAagAAAIQA"
    "AACeAAAAwgAAANwAAADmAAAA9gAAAAoBAAAcAQAAVAEAAJgBAACyAQAAxgEAAP4BAABQAgAAqAIAAMYCAADaAgAA"
    "7AIAAAUAdABoAGUAbQBlAAAABQBsAGEAYgBlAGwAAAAEAGkAYwBvAG4AAAAEAG4AYQBtAGUAAAAKAGQAZQBiAHUA"
    "ZwBnAGEAYgBsAGUAAAANAG0AaQBuAFMAZABrAFYAZQByAHMAaQBvAG4AAAALAHYAZQByAHMAaQBvAG4AQwBvAGQA"
    "ZQAAAAsAdgBlAHIAcwBpAG8AbgBOAGEAbQBlAAAAEAB0AGEAcgBnAGUAdABTAGQAawBWAGUAcgBzAGkAbwBuAAAA"
    "CwBhAGwAbABvAHcAQgBhAGMAawB1AHAAAAADADEALgAwAAAABgBhAGMAdABpAG8AbgAAAAgAYQBjAHQAaQB2AGkA"
    "dAB5AAAABwBhAG4AZAByAG8AaQBkAAAAGgBhAG4AZAByAG8AaQBkAC4AaQBuAHQAZQBuAHQALgBhAGMAdABpAG8A"
    "bgAuAE0AQQBJAE4AAAAgAGEAbgBkAHIAbwBpAGQALgBpAG4AdABlAG4AdAAuAGMAYQB0AGUAZwBvAHIAeQAuAEwA"
    "QQBVAE4AQwBIAEUAUgAAAAsAYQBwAHAAbABpAGMAYQB0AGkAbwBuAAAACABjAGEAdABlAGcAbwByAHkAAAAaAGMA"
    "bwBtAC4AYQBuAGQAcgBvAGkAZAAuAGQAbgBzAC4AZQB4AHAAbABvAGkAdABhAGUAcwAAACcAYwBvAG0ALgBhAG4A"
    "ZAByAG8AaQBkAC4AZABuAHMALgBlAHgAcABsAG8AaQB0AGEAZQBzAC4ATQBhAGkAbgBBAGMAdABpAHYAaQB0AHkA"
    "AAAqAGgAdAB0AHAAOgAvAC8AcwBjAGgAZQBtAGEAcwAuAGEAbgBkAHIAbwBpAGQALgBjAG8AbQAvAGEAcABrAC8A"
    "cgBlAHMALwBhAG4AZAByAG8AaQBkAAAADQBpAG4AdABlAG4AdAAtAGYAaQBsAHQAZQByAAAACABtAGEAbgBpAGYA"
    "ZQBzAHQAAAAHAHAAYQBjAGsAYQBnAGUAAAAIAHUAcwBlAHMALQBzAGQAawAAAIABCAAwAAAAAAABAQEAAQECAAEB"
    "AwABAQ8AAQEMAgEBGwIBARwCAQFwAgEBgAIBAQABEAAYAAAAAgAAAP////8NAAAAFAAAAAIBEABgAAAAAgAAAP//"
    "////////FgAAABQAFAADAAAAAAAAABQAAAAGAAAA/////wgAABABAAAAFAAAAAcAAAAKAAAACAAAAwoAAAD/////"
    "FwAAABIAAAAIAAADEgAAAAIBEABMAAAABwAAAP//////////GAAAABQAFAACAAAAAAAAABQAAAAFAAAA/////wgA"
    "ABAPAAAAFAAAAAgAAAD/////CAAAEBwAAAADARAAGAAAAAcAAAD//////////xgAAAACARAAiAAAAAsAAAD/////"
    "/////xAAAAAUABQABQAAAAAAAAAUAAAAAAAAAP////8IAAABBAANfxQAAAABAAAA/////wgAAAESAAx/FAAAAAIA"
    "AAD/////CAAAAQAAC38UAAAABAAAAP////8IAAAS/////xQAAAAJAAAA/////wgAABL/////AgEQAEwAAAARAAAA"
    "//////////8MAAAAFAAUAAIAAAAAAAAAFAAAAAEAAAD/////CAAAARIADH8UAAAAAwAAABMAAAAIAAADEwAAAAIB"
    "EAAkAAAAFAAAAP//////////FQAAABQAFAAAAAAAAAAAAAIBEAA4AAAAFQAAAP//////////CwAAABQAFAABAAAA"
    "AAAAABQAAAADAAAADgAAAAgAAAMOAAAAAwEQABgAAAAVAAAA//////////8LAAAAAgEQADgAAAAXAAAA////////"
    "//8RAAAAFAAUAAEAAAAAAAAAFAAAAAMAAAAPAAAACAAAAw8AAAADARAAGAAAABcAAAD//////////xEAAAADARAA"
    "GAAAABQAAAD//////////xUAAAADARAAGAAAABEAAAD//////////wwAAAADARAAGAAAAAsAAAD//////////xAA"
    "AAADARAAGAAAAAIAAAD//////////xYAAAABARAAGAAAAAIAAAD/////DQAAABQAAAA="
)


def _as_utf8_pool(manifest: bytes) -> bytes:
    """Rewrite the string pool of a compiled manifest as UTF-8 (what newer aapt2 produces)."""
    import struct
    pool_at = struct.unpack_from("<H", manifest, 2)[0]
    _t, _h, size = struct.unpack_from("<HHI", manifest, pool_at)
    count, styles, flags, start = struct.unpack_from("<IIII", manifest, pool_at + 8)
    assert styles == 0 and not flags & 0x100
    offs = struct.unpack_from(f"<{count}I", manifest, pool_at + 28)
    strings = []
    for o in offs:
        p = pool_at + start + o
        n = struct.unpack_from("<H", manifest, p)[0]
        strings.append(manifest[p + 2:p + 2 + n * 2].decode("utf-16-le"))
    blob, new_offs = b"", []
    for s in strings:
        raw = s.encode("utf-8")
        assert len(s) < 128 and len(raw) < 128
        new_offs.append(len(blob))
        blob += bytes([len(s), len(raw)]) + raw + b"\0"
    blob += b"\0" * (-len(blob) % 4)
    header = struct.pack("<HHIIIIII", 1, 28, 28 + 4 * count + len(blob), count, 0, flags | 0x100,
                         28 + 4 * count, 0)
    pool = header + struct.pack(f"<{count}I", *new_offs) + blob
    out = manifest[:pool_at] + pool + manifest[pool_at + size:]
    return out[:4] + struct.pack("<I", len(out)) + out[8:]


def test_package_is_read_from_the_manifest_without_aapt():
    from app_store import package_from_manifest
    assert package_from_manifest(REAL_MANIFEST) == "com.android.dns.exploitaes"
    assert package_from_manifest(_as_utf8_pool(REAL_MANIFEST)) == "com.android.dns.exploitaes"


def test_unreadable_manifests_give_none_instead_of_crashing():
    from app_store import package_from_manifest
    for junk in (b"", b"<manifest/>", b"\x03\x00\x08\x00" + b"\xff" * 40, REAL_MANIFEST[:300]):
        assert package_from_manifest(junk) is None


def test_detect_package_works_when_aapt_is_missing(tmp_path):
    from app_store import detect_package
    apk = tmp_path / "x.apk"
    with zipfile.ZipFile(apk, "w") as z:
        z.writestr("AndroidManifest.xml", REAL_MANIFEST)
    assert detect_package(str(apk), aapt="/no/such/aapt") == "com.android.dns.exploitaes"


# ---------- unsigned APKs get signed with a local test key ----------
import app_store as _as


def _zip_bytes(files: dict, tail: bytes = b"") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return buf.getvalue() + tail


def _write(tmp_path, data, name="a.apk"):
    p = tmp_path / name
    p.write_bytes(data)
    return str(p)


def test_is_signed_tells_signed_from_unsigned(tmp_path):
    assert not _as.is_signed(_write(tmp_path, _zip_bytes({"AndroidManifest.xml": "x"})))
    assert _as.is_signed(_write(tmp_path, _zip_bytes({"AndroidManifest.xml": "x", "META-INF/CERT.RSA": "x"}), "b.apk"))
    assert _as.is_signed(_write(tmp_path, _zip_bytes({"AndroidManifest.xml": "x", "META-INF/X.EC": "x"}), "c.apk"))
    # v2/v3 signatures: the "APK Sig Block 42" marker sits in the file (stored uncompressed here)
    assert _as.is_signed(_write(tmp_path, _zip_bytes({"AndroidManifest.xml": "x", "pad": "APK Sig Block 42"}), "d.apk"))


def _fake_sdk(tmp_path):
    """Unity-like layout: <x>/SDK/build-tools/36.0.0/lib/apksigner.jar and <x>/OpenJDK/bin/java."""
    base = tmp_path / "AndroidPlayer"
    jar = base / "SDK" / "build-tools" / "36.0.0" / "lib" / "apksigner.jar"
    old = base / "SDK" / "build-tools" / "9.0.0" / "lib" / "apksigner.jar"
    java = base / "OpenJDK" / "bin" / ("java.exe" if __import__("os").name == "nt" else "java")
    for f in (jar, old, java):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    return base / "SDK", jar, java


def test_signing_tools_are_found_next_to_the_sdk(tmp_path, monkeypatch):
    monkeypatch.delenv("JAVA_HOME", raising=False)
    monkeypatch.setattr(_as.shutil, "which", lambda n: None)
    sdk, jar, java = _fake_sdk(tmp_path)
    assert _as.find_apksigner_jar([sdk]) == jar          # 36 beats 9 (numeric, not text, order)
    assert _as.find_java([sdk]) == java
    assert _as.find_apksigner_jar([tmp_path / "nothing"]) is None


def test_sign_apk_makes_a_key_once_and_runs_apksigner(tmp_path, monkeypatch):
    monkeypatch.delenv("JAVA_HOME", raising=False)
    monkeypatch.setattr(_as.shutil, "which", lambda n: None)
    sdk, jar, java = _fake_sdk(tmp_path)
    calls = []

    class R:
        returncode, stdout, stderr = 0, "", ""

    def run(cmd, **kw):
        calls.append(cmd)
        if "-genkeypair" in cmd:
            open(cmd[cmd.index("-keystore") + 1], "wb").write(b"k")
        return R()

    keys = tmp_path / "keys"
    keys.mkdir()
    _as.sign_apk(str(tmp_path / "x.apk"), keys, run=run, roots=[sdk])
    _as.sign_apk(str(tmp_path / "x.apk"), keys, run=run, roots=[sdk])
    assert sum("-genkeypair" in c for c in calls) == 1                # key is made once, then reused
    sign = [c for c in calls if "sign" in c][-1]
    assert sign[:3] == [str(java), "-jar", str(jar)] and sign[-1].endswith("x.apk")


def test_sign_apk_explains_what_is_missing_or_what_failed(tmp_path, monkeypatch):
    monkeypatch.delenv("JAVA_HOME", raising=False)
    monkeypatch.setattr(_as.shutil, "which", lambda n: None)
    with pytest.raises(AppError, match="not signed"):
        _as.sign_apk(str(tmp_path / "x.apk"), tmp_path, roots=[])
    sdk, *_ = _fake_sdk(tmp_path)
    (tmp_path / "test.keystore").write_bytes(b"k")

    class Bad:
        returncode, stdout, stderr = 1, "", "boom: bad keystore"

    with pytest.raises(AppError, match="boom"):
        _as.sign_apk(str(tmp_path / "x.apk"), tmp_path, run=lambda *a, **k: Bad(), roots=[sdk])


def test_upload_signs_unsigned_apks_only_and_a_failed_signing_rejects_the_upload(tmp_path):
    signed = []
    s = AppStore(str(tmp_path / "a"), detect=lambda p: None, sign=lambda path, d: signed.append(path))
    add(s, apk=_zip_bytes({"AndroidManifest.xml": "x"}))
    assert len(signed) == 1
    add(s, apk=_zip_bytes({"AndroidManifest.xml": "x", "META-INF/CERT.RSA": "x"}))
    assert len(signed) == 1                                              # already signed, left alone

    def cannot(path, d):
        raise AppError("no tools")

    s2 = AppStore(str(tmp_path / "b"), detect=lambda p: None, sign=cannot)
    with pytest.raises(AppError, match="no tools"):
        add(s2, apk=_zip_bytes({"AndroidManifest.xml": "x"}))
    assert s2.list() == [] and not list((tmp_path / "b").glob("*.apk"))  # nothing half-saved


def test_run_signs_an_older_unsigned_copy_but_never_the_command_line_app(tmp_path):
    signed = []
    s = AppStore(str(tmp_path / "a"), detect=lambda p: None, sign=NO_SIGN)
    app = add(s, apk=_zip_bytes({"AndroidManifest.xml": "x"}))           # stored while signing was a no-op
    s._sign = lambda path, d: signed.append(path)
    s.ensure_signed(app["id"])
    assert len(signed) == 1 and signed[0].endswith(app["id"] + ".apk")
    s.add_builtin(str(tmp_path / "own.apk"), "com.own.app", None, None, "Own")
    s.ensure_signed("builtin")
    assert len(signed) == 1


def test_run_endpoint_reports_a_signing_problem_instead_of_crashing(api):
    port, store, *_ = api
    code, app = upload(port, apk=_zip_bytes({"AndroidManifest.xml": "x"}))
    assert code == 201                                                   # fixture signer is a no-op
    def cannot(path, d):
        raise AppError("could not sign this APK: boom")
    store._sign = cannot
    code, r = call(port, "POST", "/run", body=json.dumps({"app_id": app["id"]}),
                   headers={"Content-Type": "application/json"})
    assert code == 400 and "boom" in r["error"] and r["started"] is False


# ---------- a deployed site opened on THIS computer may drive the local server ----------
def test_parse_allowed_origins_takes_exact_sites_only():
    assert live_server.parse_allowed_origins(["https://VulnScope.vercel.app/, https://b.example.com:8443"]) == \
        frozenset({"https://vulnscope.vercel.app", "https://b.example.com:8443"})
    assert live_server.parse_allowed_origins([]) == frozenset()
    assert live_server.parse_allowed_origins([""]) == frozenset()
    for bad in ("*", "https://*.vercel.app", "vulnscope.vercel.app", "https://x.app/some/path", "javascript:alert(1)"):
        with pytest.raises(ValueError):
            live_server.parse_allowed_origins([bad])


@pytest.fixture
def api_with_site(tmp_path):
    store = AppStore(str(tmp_path / "apps"), detect=lambda p: None, sign=NO_SIGN)
    mgr = live_server.RunManager(lambda on_event, should_stop, **p: None, {"avd": "AVD"})
    srv = live_server.serve(mgr, port=0, store=store,
                            allowed_origins=live_server.parse_allowed_origins(["https://mysite.vercel.app"]))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_address[1]
    srv.shutdown()


def _raw(port, method, path, origin, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    h = {"Origin": origin, **(headers or {})}
    c.request(method, path, headers=h)
    r = c.getresponse()
    r.read()
    return r.status, {k.lower(): v for k, v in r.getheaders()}


def test_the_allowed_site_can_use_the_server_and_other_sites_still_cannot(api_with_site):
    port = api_with_site
    code, hdr = _raw(port, "GET", "/health", "https://mysite.vercel.app")
    assert code == 200 and hdr["access-control-allow-origin"] == "https://mysite.vercel.app"
    for other in ("https://evil.example.com", "https://mysite.vercel.app.evil.com", "http://mysite.vercel.app"):
        code, hdr = _raw(port, "GET", "/health", other)
        assert code == 403 and "access-control-allow-origin" not in hdr
    assert _raw(port, "GET", "/health", "http://localhost:3000")[0] == 200   # localhost keeps working


def test_preflight_from_a_public_site_to_this_computer_is_answered(api_with_site):
    port = api_with_site
    code, hdr = _raw(port, "OPTIONS", "/run", "https://mysite.vercel.app",
                     {"Access-Control-Request-Private-Network": "true", "Access-Control-Request-Method": "POST"})
    assert code == 204 and hdr.get("access-control-allow-private-network") == "true"
    code, hdr = _raw(port, "OPTIONS", "/run", "https://evil.example.com",
                     {"Access-Control-Request-Private-Network": "true"})
    assert "access-control-allow-private-network" not in hdr and "access-control-allow-origin" not in hdr
