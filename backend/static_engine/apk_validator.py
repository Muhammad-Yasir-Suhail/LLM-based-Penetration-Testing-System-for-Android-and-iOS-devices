"""Validate the private snapshot before either decoder sees it."""
import hashlib
import re
import stat
import zipfile
import zlib
from pathlib import PureWindowsPath


def validate(path, config):
    if path.suffix.lower() != ".apk" or path.stat().st_size > config.apk_bytes:
        raise ValueError("Expected a size-limited APK")
    seen, files, directories = set(), set(), set()
    total = dex = 0
    try:
        with zipfile.ZipFile(path) as archive:
            if len(archive.infolist()) > config.entries:
                raise ValueError("Archive entry limit exceeded")
            for entry in archive.infolist():
                name = entry.orig_filename.rstrip("/")
                parts = name.split("/")
                if (entry.filename != entry.orig_filename or "\\" in name or
                    any(not p or p in {".", ".."} or p.endswith((".", " ")) or
                        PureWindowsPath(p).is_reserved() or re.search(r'[<>:"|?*\x00-\x1f]', p)
                        for p in parts)):
                    raise ValueError("Unsafe archive path")
                key = name.casefold()
                parents = {"/".join(parts[:i]).casefold() for i in range(1, len(parts))}
                if key in seen or parents & files or (key in directories and not entry.is_dir()):
                    raise ValueError("Conflicting archive paths")
                directories.update(parents)
                (directories if entry.is_dir() else files).add(key)
                seen.add(key)
                kind = stat.S_IFMT(entry.external_attr >> 16)
                if kind not in (0, stat.S_IFREG, stat.S_IFDIR) or entry.flag_bits & 1:
                    raise ValueError("Unsupported archive entry")
                total += entry.file_size
                if (total > config.expanded or entry.file_size > 1000 * max(1, entry.compress_size)
                    or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                    raise ValueError("Archive expansion or compression limit")
                with archive.open(entry) as stream:
                    prefix = stream.read(112)
                    if re.fullmatch(r"classes(?:[2-9]|[1-9]\d+)?\.dex", name):
                        if len(prefix) < 112 or not re.match(rb"dex\n0\d\d\x00", prefix):
                            raise ValueError("Invalid DEX header")
                        dex += 1
                    if name == "AndroidManifest.xml" and not prefix:
                        raise ValueError("Empty Manifest")
                    while stream.read(65536):
                        pass  # Verify CRC and local header before invoking external tools.
            if not {"AndroidManifest.xml", "classes.dex"}.issubset(archive.namelist()):
                raise ValueError("Standalone APK requires AndroidManifest.xml and classes.dex")
    except (zipfile.BadZipFile, EOFError, zlib.error, RuntimeError, NotImplementedError) as error:
        raise ValueError("Corrupt or unsupported APK") from error
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest(), dex
