"""Start the local dashboard services and clean up only their owned processes."""

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

import psutil
from android_sdk import resolve_sdk


ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / ".vulnscope"


def get_json(port, route, headers=None):
    request = Request(f"http://127.0.0.1:{port}{route}", headers=headers or {})
    with urlopen(request, timeout=2) as response:
        return json.load(response)


def static_ready():
    token = (PRIVATE / "service-token").read_text(encoding="utf-8").strip()
    return get_json(8765, "/health", {"Authorization": f"Bearer {token}"}).get("available") is True


def port_busy(port):
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return True
    return False


def port_owner(port):
    try:
        owners = set()
        for connection in psutil.net_connections(kind="tcp"):
            if connection.status != psutil.CONN_LISTEN or connection.laddr.port != port:
                continue
            pid = connection.pid
            if pid is None:
                continue
            try:
                name = psutil.Process(pid).name()
            except (psutil.Error, OSError):
                name = "unknown process"
            owners.add(f"PID {pid} ({name})")
        return ", ".join(sorted(owners)) or "owner unavailable"
    except (psutil.Error, OSError):
        return "owner unavailable"


def is_ready(check):
    try:
        return bool(check())
    except (OSError, ValueError, AttributeError, URLError):
        return False


def start(owned, name, port, command, check, env=None):
    if port_busy(port):
        if not is_ready(check):
            raise RuntimeError(f"Port {port} is occupied: {port_owner(port)}; expected {name}.")
        print(f"{name}: reusing verified service on port {port}", flush=True)
        return
    process = subprocess.Popen(command, cwd=ROOT, env=env,
                               creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    owned.append(process)
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"{name} exited with code {process.returncode}.")
        if is_ready(check):
            print(f"{name}: ready on port {port}", flush=True)
            return
        time.sleep(0.4)
    raise RuntimeError(f"{name} did not become ready on port {port}.")


def stop_owned(owned):
    for process in reversed(owned):
        try:
            parent = psutil.Process(process.pid)
            if process.poll() is not None:
                continue
            children = parent.children(recursive=True)
            parent.terminate()
            for child in children:
                try:
                    child.terminate()
                except psutil.NoSuchProcess:
                    pass
        except psutil.NoSuchProcess:
            pass


def default_app_args():
    apk = ROOT / "member3/apks/AndroGoat.apk"
    if apk.is_file():
        return ["--apk", str(apk), "--package", "owasp.sat.agoat"]
    print("Default AndroGoat APK missing. You can select an APK in Dynamic Recon.", flush=True)
    return []


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--avd", help="Optional existing AVD on Member 03's configured laptop")
    parser.add_argument("--sdk", help="Android SDK directory for Dynamic Recon")
    parser.add_argument("--recon-port", type=int, default=8766)
    args = parser.parse_args()
    if args.avd and (not 1 <= args.recon_port <= 65535 or args.recon_port in {3000, 8765, 11434}):
        parser.error("Use a distinct Dynamic Recon port.")
    if not (ROOT / ".next/BUILD_ID").is_file():
        raise RuntimeError("Run npm.cmd run build first.")
    node = shutil.which("node")
    ollama = shutil.which("ollama")
    if not node:
        raise RuntimeError("Make sure Node.js is installed and on PATH.")

    owned = []
    try:
        start(owned, "Static engine", 8765, [sys.executable, "-m", "backend.static_engine.api"], static_ready)
        ollama_env = {**os.environ, "OLLAMA_HOST": "127.0.0.1:11434",
                      "OLLAMA_MODELS": str(PRIVATE / "ollama-models"), "OLLAMA_NO_CLOUD": "1",
                      "OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1"}
        if ollama:
            optional = []
            try:
                start(optional, "Ollama", 11434, [ollama, "serve"],
                      lambda: isinstance(get_json(11434, "/api/tags").get("models"), list), ollama_env)
                owned.extend(optional)
            except (OSError, RuntimeError) as error:
                stop_owned(optional)
                print(f"Ollama unavailable: {error}", flush=True)
        recon_env, tools = resolve_sdk(args.sdk) if args.avd else (None, {})
        if args.avd and not all(tools.values()):
            missing = ", ".join(name for name, location in tools.items() if not location)
            print(f"Dynamic Recon not started: missing {missing}. Set -Sdk or check PATH.", flush=True)
        elif args.avd:
            start(owned, "Dynamic Recon", args.recon_port,
                  [sys.executable, "member3/live_server.py", "--avd", args.avd, "--port", str(args.recon_port),
                   "--apps-dir", str(PRIVATE / "member3/apps"), "--out", str(PRIVATE / "member3/screen_graph_live.json"),
                   *default_app_args()],
                  lambda: (health := get_json(args.recon_port, "/health")).get("ok") is True
                  and health.get("avd") == args.avd, recon_env)
        start(owned, "Dashboard", 3000, [node, "node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1"],
              lambda: get_json(3000, "/api/copilot").get("state") in {"ready", "offline", "model_missing"})
        if not is_ready(lambda: get_json(3000, "/api/copilot").get("state") == "ready"):
            print("Copilot is using static ordering. See MODEL_SETUP.md to register the configured model.", flush=True)
        print("Open http://127.0.0.1:3000/static-analysis", flush=True)
        if owned:
            print("Press Ctrl+C to stop services started by this command.", flush=True)
        while owned:
            if any(process.poll() is not None for process in owned):
                raise RuntimeError("A managed service exited. Check its output above.")
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        stop_owned(owned)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError) as error:
        sys.exit(str(error))
