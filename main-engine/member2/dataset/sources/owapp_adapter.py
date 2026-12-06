"""Adapter for the OWApp Benchmark of OWASP-MASTG vulnerable Android apps.

Source (cite this):
    L. Ferrari, F. Pagano, L. Verderame, A. Merlo, "The OWApp Benchmark: An
    OWASP-Compliant Vulnerable Android App Dataset", IEEE EuroS&PW 2025, pp. 569-580.
    DOI 10.1109/EuroSPW67616.2025.00072.  Licence: MIT.
    Artifact: https://github.com/Mobile-IoT-Security-Lab/OWApp-Benchmarking-Suite

Layout (from the repo): a ``src/`` tree (and a buildable ``apk/`` tree) with one folder
per MASTG category, each holding vulnerable app projects.

OWApp provides *apps*, not ready-made findings. Real findings come from running the
project's own static analyser (Member 1) over each app. This adapter therefore:
  * enumerates the apps per MASTG category from a **local** OWApp checkout, and
  * accepts an optional ``analyzer`` callback that returns real findings for an app path.
Without an analyzer it emits one category-level record per app (a traceable placeholder
that marks exactly where the analyser's findings attach). It downloads nothing and builds
no APKs.
"""

from __future__ import annotations

import os
from typing import Any, Callable, Optional

SOURCE = "owapp:Mobile-IoT-Security-Lab/OWApp-Benchmarking-Suite (Ferrari et al., IEEE EuroS&PW 2025)"

# The 7 MASTG categories OWApp is organised by -> a representative MASVS control.
MASTG_CATEGORY_MASVS: dict[str, str] = {
    "storage": "MASVS-STORAGE-1",
    "crypto": "MASVS-CRYPTO-1",
    "authentication": "MASVS-AUTH-2",
    "network": "MASVS-NETWORK-1",
    "platform": "MASVS-PLATFORM-1",
    "code": "MASVS-CODE-1",
    "resilience": "MASVS-RESILIENCE-1",
}

# A finding -> callback that yields real findings for one app directory.
Analyzer = Callable[[str], list[dict[str, Any]]]


def _norm(name: str) -> str:
    return name.strip().lower().replace(" ", "_")


def list_apps(owapp_root: str) -> list[dict[str, str]]:
    """Enumerate apps as {category, app, path} from a local OWApp checkout.

    Looks under ``src/`` (preferred) or ``apk/`` for the 7 category folders, then one level
    down for app projects.
    """
    apps: list[dict[str, str]] = []
    base = None
    for candidate in ("src", "apk", "BenchmarkSuite", "."):
        p = os.path.join(owapp_root, candidate)
        if os.path.isdir(p) and any(_norm(d) in MASTG_CATEGORY_MASVS for d in os.listdir(p)):
            base = p
            break
    if base is None:
        return apps
    for cat_dir in sorted(os.listdir(base)):
        cat = _norm(cat_dir)
        if cat not in MASTG_CATEGORY_MASVS:
            continue
        cat_path = os.path.join(base, cat_dir)
        if not os.path.isdir(cat_path):
            continue
        for app_dir in sorted(os.listdir(cat_path)):
            app_path = os.path.join(cat_path, app_dir)
            if os.path.isdir(app_path):
                apps.append({"category": cat, "app": app_dir, "path": app_path})
    return apps


def findings_from_owapp(owapp_root: str, analyzer: Optional[Analyzer] = None) -> list[dict[str, Any]]:
    """Produce finding records from a local OWApp checkout.

    With ``analyzer`` (e.g. Member 1's static analyser), each app yields its real findings,
    tagged with OWApp provenance. Without one, each app yields a single category-level
    placeholder record so the pipeline is runnable and traceable end to end.
    """
    out: list[dict[str, Any]] = []
    for entry in list_apps(owapp_root):
        cat, app, path = entry["category"], entry["app"], entry["path"]
        masvs = MASTG_CATEGORY_MASVS[cat]
        if analyzer is not None:
            for finding in analyzer(path):
                finding.setdefault("owasp", masvs)
                finding["source"] = SOURCE
                finding["source_app"] = app
                finding["mastg_category"] = cat
                out.append(finding)
        else:
            out.append({
                "category": cat,
                "owasp": masvs,
                "source": SOURCE,
                "source_app": app,
                "mastg_category": cat,
                "needs_analyzer": True,
                "evidence": f"OWApp '{cat}' app '{app}' - run the static analyser on {path} to extract findings.",
            })
    return out


if __name__ == "__main__":
    import argparse
    import json

    ap = argparse.ArgumentParser(description="Enumerate OWApp apps / category-level findings from a local checkout")
    ap.add_argument("owapp_root", help="path to a cloned OWApp-Benchmarking-Suite checkout")
    args = ap.parse_args()
    apps = list_apps(args.owapp_root)
    print(f"Found {len(apps)} apps across {len({a['category'] for a in apps})} MASTG categories")
    by_cat: dict[str, int] = {}
    for a in apps:
        by_cat[a["category"]] = by_cat.get(a["category"], 0) + 1
    print("by category:", json.dumps(by_cat, sort_keys=True))
