"""Run from repository root using python -m backend.static_engine.cli."""
import argparse
import json
import sys
from pathlib import Path
from .config import Config
from .toolchain import health
from .pipeline import analyze
from .schema_exporter import save,SCHEMA
def main():
    p=argparse.ArgumentParser()
    p.add_argument("command",choices=["health","analyze","validate"])
    p.add_argument("path",nargs="?")
    a=p.parse_args(); cfg=Config()
    try:
        if a.command=="health":
            cfg.jobs.mkdir(parents=True,exist_ok=True)
            print(json.dumps(health(cfg,cfg.jobs),indent=2))
        elif a.command=="analyze":
            print(analyze(Path(a.path),cfg))
        else:
            report=json.loads(Path(a.path).read_text(encoding="utf-8")); save(report,a.path); print("valid")
    except Exception as e:
        print(type(e).__name__+": analysis failed, inspect configuration and input",file=sys.stderr); return 1
    return 0
if __name__=="__main__": sys.exit(main())
