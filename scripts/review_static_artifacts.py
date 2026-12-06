"""Re-extract an existing private job while preserving the original reports."""
import argparse
import hashlib
import json
import shutil
from pathlib import Path
from backend.static_engine.config import Config
from backend.static_engine.pipeline import extract
from backend.static_engine.toolchain import health
p=argparse.ArgumentParser()
p.add_argument("job")
args=p.parse_args()
work=Path(args.job).resolve()
old=json.loads((work/"app_schema.json").read_text())
backup=work/"app_schema.v1.backup.json"
if not backup.exists():shutil.copyfile(work/"app_schema.json",backup)
telemetry=json.loads((work/"telemetry.json").read_text())
versions=health(Config(),work)
tools={n:dict(status=telemetry[n]["status"],exit_code=telemetry[n]["exit_code"],version=versions[n]["version"]) for n in ("jadx","apktool")}
r=extract(work,old["artifact_hashes"]["apk_sha256"],tools,Config())
print(r["analysis_status"],r["application"],r["sdk"],r["parsing_statistics"])
