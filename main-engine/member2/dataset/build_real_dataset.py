"""Build the REAL, sourced training dataset from public datasets.

Combines:
  * real code-repair pairs from the Android violation->fix dataset (violations_adapter), and
  * optionally, real findings from OWApp apps (owapp_adapter + your static analyser),
into one ``dataset_real.jsonl`` where every example carries ``source`` provenance.

The project's synthetic generator (``build_dataset.py``) remains available as a documented
*augmentation* layer; this module is the sourced core. Run it against LOCAL checkouts you
cloned yourself - see ``sources/BUILD_REAL_DATASET.md``. It downloads nothing.
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional

from member2.dataset.sources import owapp_adapter, violations_adapter

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "dataset_real.jsonl")


def build_real(violations_csv: Optional[str] = None,
               owapp_root: Optional[str] = None,
               out_path: str = DEFAULT_OUT) -> dict[str, Any]:
    examples: list[dict[str, Any]] = []
    counts: dict[str, int] = {}

    if violations_csv:
        rep = violations_adapter.load_examples(violations_csv)
        examples += rep
        counts["violations_repair_pairs"] = len(rep)

    if owapp_root:
        findings = owapp_adapter.findings_from_owapp(owapp_root)  # pass analyzer= for real findings
        examples += [{"task": "finding", **f} for f in findings]
        counts["owapp_findings"] = len(findings)

    with open(out_path, "w", encoding="utf-8") as f:
        for ex in examples:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")

    counts["total"] = len(examples)
    counts["path"] = out_path
    return counts


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Build dataset_real.jsonl from cited public datasets")
    ap.add_argument("--violations-csv", default=None, help="path to the cloned violations repo's dataset.csv")
    ap.add_argument("--owapp-root", default=None, help="path to a cloned OWApp-Benchmarking-Suite checkout")
    ap.add_argument("-o", "--out", default=DEFAULT_OUT)
    args = ap.parse_args()

    if not args.violations_csv and not args.owapp_root:
        raise SystemExit("Give --violations-csv and/or --owapp-root. See sources/BUILD_REAL_DATASET.md")

    res = build_real(args.violations_csv, args.owapp_root, args.out)
    print(json.dumps(res, indent=2))
