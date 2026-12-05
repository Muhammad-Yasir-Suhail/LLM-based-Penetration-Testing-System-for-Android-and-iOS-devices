"""Direct Java launch bypasses cmd.exe and bundled .bat wrappers on Windows."""
import os
import shutil
import subprocess
import time
import atexit
import threading
from pathlib import Path

import psutil
from .config import TOOLS,native_path

_active=set()
_active_lock=threading.Lock()

def stop_active_tools():
    """Clean up only processes launched by this engine when its host exits."""
    with _active_lock:
        processes=list(_active)
    for process in processes:
        if process.poll() is None:
            try:
                process.kill()
                process.wait(timeout=5)
            except (OSError,subprocess.TimeoutExpired):
                pass

atexit.register(stop_active_tools)



def executable(env, candidates):
    configured = os.getenv(env)
    paths = [Path(configured)] if configured else list(candidates)
    return next((str(p.resolve()) for p in paths if p and p.is_file()), None)


def commands(cfg):
    java = executable("VULNSCOPE_JAVA", [*sorted(TOOLS.glob("*/bin/java.exe")),
                                          Path(shutil.which("java") or ".")])
    jadx = executable("VULNSCOPE_JADX_JAR", sorted(TOOLS.glob("lib/jadx-*-all.jar")))
    apktool = executable("VULNSCOPE_APKTOOL_JAR", [TOOLS / "apktool.jar"])
    base = [java, f"-Xmx{cfg.heap}m", "-XX:ActiveProcessorCount=2", "-Djava.awt.headless=true"]
    return {"java": [java] if java else None,
            "jadx": base + ["-cp", jadx, "jadx.cli.JadxCLI"] if java and jadx else None,
            "apktool": base + ["-jar", apktool] if java and apktool else None}


def footprint(path, max_bytes, max_files):
    count = size = 0
    for base, dirs, names in os.walk(native_path(path), followlinks=False):
        for name in dirs + names:
            p = Path(base) / name
            try:
                info = p.lstat()
            except FileNotFoundError:
                continue
            if p.is_symlink() or getattr(info, "st_file_attributes", 0) & 1024:
                raise ValueError("Unexpected artifact link")
            count += 1
            size += info.st_size
            if count > max_files or size > max_bytes:
                raise ValueError("Artifact budget exceeded")
    return size


def execute(args, work, cfg, version=False):
    start = time.monotonic()
    result = dict(status="unavailable", exit_code=None, seconds=0, peak_rss_bytes=0, version=None)
    if not args:
        return result
    # Decompiler output can contain source literals. Discard it at the OS boundary.
    import tempfile
    log = tempfile.TemporaryFile(dir=work) if version else None
    import threading
    import re
    diagnostics=set()
    log_limit=threading.Event()
    output_bytes=0
    def consume(stream):
        nonlocal output_bytes
        # Keep only exception class names and numeric error counts, never source text.
        for line in iter(lambda: stream.readline(8193),b""):
            output_bytes+=len(line)
            if output_bytes>8*1024*1024:log_limit.set()
            if len(line)>8192: continue
            for name in re.findall(rb"(?:java|jadx)\.[A-Za-z.]+(?:Exception|Error)",line):
                diagnostics.add(name.decode()) if len(diagnostics)<20 else None
            count=re.search(rb"(?:errors, count:|errors:)\s*(\d+)",line)
            if count:diagnostics.add("decompiler_errors="+count[1].decode())

    proc=None
    try:
        safe_env = {k: v for k, v in os.environ.items() if k.upper() in
                    {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "HOME", "USERPROFILE", "LOCALAPPDATA", "LANG"}}
        for key,folder in (("JADX_CONFIG_DIR","jadx-config"),("JADX_CACHE_DIR","jadx-cache"),("TEMP","temp"),("TMP","temp")):
            directory=Path(work)/folder
            directory.mkdir(exist_ok=True,parents=True)
            safe_env[key]=str(directory.resolve())
        with subprocess.Popen(args, cwd=work, env=safe_env, stdin=subprocess.DEVNULL,
                              stdout=log or subprocess.PIPE, stderr=subprocess.STDOUT,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
            with _active_lock:
                _active.add(proc)
            reader=None
            if not version:
                reader=threading.Thread(target=consume,args=(proc.stdout,),daemon=True)
                reader.start()
            monitor = psutil.Process(proc.pid)
            next_check=0
            status = "ok"
            try:
                while proc.poll() is None:
                    if log_limit.is_set():
                        status="output_limit"
                        break
                    if time.monotonic() - start > cfg.timeout:
                        status = "timeout"
                        break
                    if not version and time.monotonic()>=next_check:
                        footprint(work, cfg.output + cfg.apk_bytes, cfg.entries * 3)
                        next_check=time.monotonic()+2
                    elif version and log.tell() > 8192:
                        status = "output_limit"
                        break
                    try:
                        rss = monitor.memory_info().rss
                        result["peak_rss_bytes"] = max(rss, result["peak_rss_bytes"])
                    except psutil.NoSuchProcess:
                        pass
                    time.sleep(0.15)
            except ValueError:
                status = "output_limit"
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
                if reader:reader.join(timeout=2)
            result.update(exit_code=proc.returncode, status=status if status != "ok" or proc.returncode == 0 else "failed")
            if log and result["status"] == "ok":
                import re
                log.seek(0)
                output = log.read(8192)
                found = re.search(rb'^\s*(\d+\.\d+(?:\.\d+)?(?:_\d+)?)\s*$', output, re.M)
                if found:
                    result["version"] = found.group(1).decode()
                found = None if found else re.search(rb'(?<![\w.])\d+\.\d+(?:\.\d+)?(?:_\d+)?', output)
                if found: result["version"] = found.group().decode()
    except OSError:
        result["status"] = "launch_error"
    finally:
        if proc:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            with _active_lock:
                _active.discard(proc)
        if log:
            log.close()
    result["diagnostic_codes"] = sorted(diagnostics)[:20]
    result["diagnostic"] = "Tool completed" if result["status"] == "ok" else "Tool " + result["status"] + ". Raw tool output suppressed to protect source literals."
    result["seconds"] = round(time.monotonic() - start, 3)
    return result


def health(cfg, work):
    return {name: execute(cmd + ["-version" if name == "java" else "--version"] if cmd else None,
                          work, cfg, True) for name, cmd in commands(cfg).items()}
