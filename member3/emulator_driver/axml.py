"""Read a compiled (binary) AndroidManifest.xml without any Android tools.

Two jobs: the package name of an APK, and the list of screens an app lets *other* apps open
(exported activities and deep links). Tapping can only find screens that are reachable by tapping;
this finds the rest. Pure Python, no dependencies.
"""
from __future__ import annotations

import re
import struct
from typing import Iterator, Optional

PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")

_STRING_POOL, _START, _END = 0x0001, 0x0102, 0x0103
_T_STRING, _T_BOOL = 0x03, 0x12


def _strings(data: bytes, off: int) -> list[str]:
    """Decode the string pool chunk that starts at `off`."""
    count, _styles, flags, strings_start = struct.unpack_from("<IIII", data, off + 8)
    utf8 = bool(flags & 0x100)
    offsets = struct.unpack_from(f"<{count}I", data, off + 28)
    base = off + strings_start
    out = []
    for o in offsets:
        pos = base + o
        if utf8:
            n = data[pos]
            pos += 2 if n & 0x80 else 1                   # skip the character count
            b = data[pos]
            pos += 1
            if b & 0x80:
                b = ((b & 0x7F) << 8) | data[pos]
                pos += 1
            out.append(data[pos:pos + b].decode("utf-8", "replace"))
        else:
            n = struct.unpack_from("<H", data, pos)[0]
            pos += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, pos)[0]
                pos += 2
            out.append(data[pos:pos + n * 2].decode("utf-16-le", "replace"))
    return out


def _events(manifest: bytes) -> Iterator[tuple[str, str, dict]]:
    """Yield ("start", tag, {attr: value}) and ("end", tag, {}) in document order."""
    strings: list[str] = []
    pos = struct.unpack_from("<H", manifest, 2)[0]            # skip the file header
    while pos + 8 <= len(manifest):
        ctype, _hsize, size = struct.unpack_from("<HHI", manifest, pos)
        if size < 8:
            return
        if ctype == _STRING_POOL:
            strings = _strings(manifest, pos)
        elif ctype in (_START, _END):
            tag = strings[struct.unpack_from("<I", manifest, pos + 20)[0]]
            attrs: dict = {}
            if ctype == _START:
                attr_start, attr_size, attr_count = struct.unpack_from("<HHH", manifest, pos + 24)
                first = pos + 16 + attr_start
                for i in range(attr_count):
                    a = first + i * attr_size
                    _ns, name_i, raw, _sz, _r0, dtype, data = struct.unpack_from("<IIIHBBI", manifest, a)
                    value = None
                    if raw != 0xFFFFFFFF:
                        value = strings[raw]
                    elif dtype == _T_STRING:
                        value = strings[data]
                    elif dtype == _T_BOOL:
                        value = bool(data)
                    attrs[strings[name_i]] = value
            yield ("start" if ctype == _START else "end", tag, attrs)
        pos += size


def package_from_manifest(manifest: bytes) -> Optional[str]:
    """The `package` attribute of <manifest>, or None if it can't be read."""
    try:
        for kind, tag, attrs in _events(manifest):
            if kind == "start":
                value = attrs.get("package") if tag == "manifest" else None
                return value if value and PACKAGE_RE.match(value) else None
    except (struct.error, IndexError, UnicodeDecodeError):
        return None
    return None


def parse_manifest(manifest: bytes) -> dict:
    """{"package": str|None, "activities": [{"name", "exported", "enabled", "filters": [...]}]}.

    Each filter is {"actions": [...], "categories": [...], "data": [{"scheme", "host", "path", ...}]}.
    activity-alias entries are included under their own name, because that is what can be launched.
    Returns an empty result for a manifest that can't be read."""
    result: dict = {"package": None, "activities": []}
    try:
        stack: list[str] = []
        activity = None
        flt = None
        for kind, tag, attrs in _events(manifest):
            if kind == "start":
                stack.append(tag)
                if tag == "manifest":
                    result["package"] = attrs.get("package")
                elif tag in ("activity", "activity-alias"):
                    activity = {"name": attrs.get("name"), "exported": attrs.get("exported"),
                                "enabled": attrs.get("enabled"), "filters": []}
                    result["activities"].append(activity)
                elif tag == "intent-filter" and activity is not None:
                    flt = {"actions": [], "categories": [], "data": []}
                    activity["filters"].append(flt)
                elif flt is not None and tag == "action" and attrs.get("name"):
                    flt["actions"].append(attrs["name"])
                elif flt is not None and tag == "category" and attrs.get("name"):
                    flt["categories"].append(attrs["name"])
                elif flt is not None and tag == "data":
                    flt["data"].append({k: v for k, v in attrs.items()
                                        if k in ("scheme", "host", "port", "path", "pathPrefix",
                                                 "pathPattern", "mimeType") and isinstance(v, str)})
            else:
                if stack:
                    stack.pop()
                if tag == "intent-filter":
                    flt = None
                elif tag in ("activity", "activity-alias"):
                    activity = None
    except (struct.error, IndexError, UnicodeDecodeError):
        return {"package": None, "activities": []}
    return result


def _class_name(package: str, name: str) -> str:
    if name.startswith("."):
        return package + name
    return name if "." in name else f"{package}.{name}"


def entry_points(manifest: bytes, package: str = None, limit: int = 40) -> list[tuple[str, list[str]]]:
    """Ways to open screens without tapping: [(label, `am start` arguments)].

    - every enabled activity another app may open: exported="true", or an intent filter (which
      made an activity exported on older Android) - except the normal launcher screen, which the
      tap exploration already starts from;
    - every web-link style address the app declares (scheme://host/path with a VIEW filter)."""
    info = parse_manifest(manifest)
    package = package or info["package"]
    if not package:
        return []
    out: list[tuple[str, list[str]]] = []
    seen_links: set[str] = set()
    for act in info["activities"]:
        name = act["name"]
        if not name or act["enabled"] is False:
            continue
        cls = _class_name(package, name)
        launcher = any("android.intent.action.MAIN" in f["actions"]
                       and "android.intent.category.LAUNCHER" in f["categories"] for f in act["filters"])
        exported = act["exported"] is True or (act["exported"] is None and bool(act["filters"]))
        if exported and not launcher:
            out.append((f"intent: {cls.rsplit('.', 1)[-1]}", ["-n", f"{package}/{cls}"]))
        for f in act["filters"]:
            if "android.intent.action.VIEW" not in f["actions"] or not (exported or launcher):
                continue
            for d in f["data"]:
                scheme = d.get("scheme")
                if not scheme or scheme in ("http", "https") and not d.get("host"):
                    continue
                uri = f"{scheme}://{d.get('host', '')}{d.get('path') or d.get('pathPrefix') or ''}"
                if uri in seen_links:
                    continue
                seen_links.add(uri)
                out.append((f"deeplink: {uri}", ["-a", "android.intent.action.VIEW",
                                                 "-c", "android.intent.category.BROWSABLE",
                                                 "-d", uri, package]))
    return out[:limit]
