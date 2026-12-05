"""mitmproxy addon file.  Run:

    mitmdump -p 8080 -s config/mitm_scope_addon.py

Environment variables (optional):
    SCOPE_CONFIG  path to the scope file, .yaml or .json   (default: config/scope.yaml)
    SCOPE_REPORT  where to write the traffic report         (default: scope_report.json)

Self-contained on purpose: it loads emulator_driver/scope.py by file path, so it
also works with the standalone mitmproxy build that does not have lxml/adb deps.
"""
import importlib.util
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "m3_scope", os.path.join(_HERE, "..", "emulator_driver", "scope.py"))
_scope = importlib.util.module_from_spec(_spec)
sys.modules["m3_scope"] = _scope          # dataclasses need the module to be registered
_spec.loader.exec_module(_scope)

_cfg = os.environ.get("SCOPE_CONFIG", os.path.join(_HERE, "scope.yaml"))
if _cfg.lower().endswith(".json"):
    with open(_cfg, encoding="utf-8") as _f:
        _filter = _scope.ScopeFilter.from_dict(json.load(_f))
else:
    _filter = _scope.ScopeFilter.from_yaml(_cfg)

addons = [_scope.mitmproxy_addon(_filter, report_path=os.environ.get("SCOPE_REPORT", "scope_report.json"))]
