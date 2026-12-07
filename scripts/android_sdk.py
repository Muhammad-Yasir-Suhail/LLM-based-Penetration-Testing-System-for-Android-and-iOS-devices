"""Resolve Android tools without changing the parent environment."""

import os
from pathlib import Path
import shutil


def resolve_sdk(explicit=None, environment=None):
    env = dict(os.environ if environment is None else environment)
    sdk = explicit or env.get("ANDROID_HOME") or env.get("ANDROID_SDK_ROOT")
    if sdk:
        root = Path(sdk).expanduser().resolve()
        env["ANDROID_HOME"] = env["ANDROID_SDK_ROOT"] = str(root)
        env["PATH"] = os.pathsep.join(
            [str(root / "platform-tools"), str(root / "emulator"), env.get("PATH", "")]
        )
    tools = {name: shutil.which(name, path=env.get("PATH", "")) for name in ("adb", "emulator")}
    return env, tools
