import importlib.util
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from android_sdk import resolve_sdk

spec = importlib.util.spec_from_file_location("start_local", Path(__file__).with_name("start-local.py"))
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)


@pytest.mark.parametrize("source", ["explicit", "ANDROID_HOME", "ANDROID_SDK_ROOT", "PATH"])
def test_sdk_precedence(tmp_path, source, monkeypatch):
    root = tmp_path / "SDK With Spaces"
    for directory in ("platform-tools", "emulator"):
        (root / directory).mkdir(parents=True)
    env = {"PATH": "existing"}
    if source != "PATH":
        env["ANDROID_SDK_ROOT"] = str(tmp_path / "ignored root")
    if source in ("explicit", "ANDROID_HOME"):
        env["ANDROID_HOME"] = str(tmp_path / "ignored home")
    if source in env:
        env[source] = str(root)
    original = env.copy()
    which = Mock(side_effect=lambda name, path: name)
    monkeypatch.setattr(launcher.shutil, "which", which)
    child, tools = resolve_sdk(str(root) if source == "explicit" else None, env)
    assert env == original and tools == {"adb": "adb", "emulator": "emulator"}
    if source == "PATH":
        assert child == env
    else:
        assert child["PATH"].split(os.pathsep)[:2] == [str(root / "platform-tools"), str(root / "emulator")]


@pytest.mark.parametrize("android_ready", [True, False])
def test_start_without_ollama(tmp_path, monkeypatch, capsys, android_ready):
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    (tmp_path / ".next").mkdir()
    (tmp_path / ".next/BUILD_ID").touch()
    apk = tmp_path / "member3/apks/AndroGoat.apk"
    apk.parent.mkdir(parents=True)
    apk.touch()
    monkeypatch.setattr(sys, "argv", ["start-local.py", "--avd", "Test AVD", "--sdk", "SDK With Spaces"])
    monkeypatch.setattr(launcher.shutil, "which", lambda name: "node" if name == "node" else None)
    monkeypatch.setattr(launcher, "get_json", lambda *args: {"state": "offline"})
    tools = {"adb": "adb", "emulator": "emulator" if android_ready else None}
    monkeypatch.setattr(launcher, "resolve_sdk", lambda path: ({"PATH": path}, tools))
    start = Mock()
    monkeypatch.setattr(launcher, "start", start)
    launcher.main()
    calls = start.call_args_list
    assert [call.args[1] for call in calls] == (["Static engine", "Dynamic Recon", "Dashboard"]
                                              if android_ready else ["Static engine", "Dashboard"])
    if android_ready:
        assert calls[1].args[3][-4:] == ["--apk", str(apk), "--package", "owasp.sat.agoat"]
        assert calls[1].args[5]["PATH"] == "SDK With Spaces"
    assert "Copilot is using static ordering" in capsys.readouterr().out


def test_missing_default_apk(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(launcher, "ROOT", tmp_path)
    assert launcher.default_app_args() == []
    assert "APK missing" in capsys.readouterr().out


@pytest.mark.parametrize("port", [8765, 8766, 3000])
def test_port_conflict(port, monkeypatch):
    monkeypatch.setattr(launcher, "port_busy", lambda port: True)
    monkeypatch.setattr(launcher.psutil, "net_connections", lambda **kwargs: [
        SimpleNamespace(status=launcher.psutil.CONN_LISTEN, laddr=SimpleNamespace(port=port), pid=42)
    ])
    monkeypatch.setattr(launcher.psutil, "Process", lambda pid: SimpleNamespace(name=lambda: "listener"))
    popen = Mock()
    monkeypatch.setattr(subprocess, "Popen", popen)
    with pytest.raises(RuntimeError, match=rf"Port {port}.*PID 42 \(listener\)"):
        launcher.start([], "Service", port, [], lambda: False)
    popen.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell setup")
def test_setup_selects_python_312(tmp_path):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    source = Path(__file__).parent
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("setup.ps1", "project-python.ps1"):
        (scripts / name).write_bytes((source / name).read_bytes())
    command = r"""
      function Get-Command { param($Name,$CommandType,$ErrorAction)
        [pscustomobject]@{Source='Mock-Py'} }
      function Mock-Py { Write-Output ("PY ARGS " + ($args -join ' ')); $global:LASTEXITCODE=0 }
      try { & ./scripts/setup.ps1 } catch { Write-Output $_.Exception.Message }
    """
    result = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                             "-Command", command], cwd=tmp_path, capture_output=True, text=True, timeout=20)
    assert "PY ARGS -3.12 -c" in result.stdout
    assert "PY ARGS -3.12 -m venv .venv" in result.stdout
    assert "-3.14" not in result.stdout

def test_project_python_policy_and_member_requirements():
    import re
    scripts = Path(__file__).parent
    setup = (scripts / "setup.ps1").read_text()
    assert "-r main-engine/member2/requirements.txt" in setup
    code = re.search(r"\$PythonVersionCheck = '([^']+)'", (scripts / "project-python.ps1").read_text()).group(1)
    for minor, expected in [(10, 1), (12, 0), (14, 0), (15, 1)]:
        probe = f"import sys; sys.version_info = (3,{minor},7);" + code
        assert subprocess.run([sys.executable, "-c", probe]).returncode == expected
