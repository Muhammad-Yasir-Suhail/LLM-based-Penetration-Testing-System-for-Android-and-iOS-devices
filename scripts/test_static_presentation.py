"""Read-only presentation-contract checks against the running local dashboard."""
import argparse
import json
import os
import urllib.request
from pathlib import Path

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument("job")
args=parser.parse_args()
job=Path(args.job).name
base="http://127.0.0.1:3000/api/static-engine"
def read(query):
    with urllib.request.urlopen(base+query,timeout=15) as response:
        assert response.status==200
        return json.load(response)
presentation=read("?id="+job+"&presentation=1")
jobs=Path(os.environ.get("VULNSCOPE_JOBS",root/".vulnscope/jobs"))
assert presentation["schema_bytes"]==(jobs/job/"app_schema.json").stat().st_size
telemetry=json.loads((jobs/job/"telemetry.json").read_text())
assert presentation["telemetry"]==telemetry
benchmarks=read("?benchmarks=1")
assert {"hello","insecurebank","androgoat"}<={b["id"] for b in benchmarks}
unknown=read("?id="+"f"*32+"&presentation=1")
assert unknown==dict(schema_bytes=None,telemetry=None)
print("4 read-only presentation checks passed")
