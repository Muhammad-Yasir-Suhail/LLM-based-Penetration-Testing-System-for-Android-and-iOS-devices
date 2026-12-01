"""Build the Frida error-driven repair dataset (architecture Step 7: Intra-Reflection loop).

Training core (Option A): documented fault-injection over REAL correct scripts
  - the 16 verified in-repo templates (always), plus any local permissive corpora.
Held-out gold (Option B): REAL before->after fixes mined from git history (frida_gold),
  kept separate for validation.

Outputs:
  dataset_frida_repair.jsonl        - training core (fault-injected, real scripts)
  dataset_frida_repair.gold.jsonl   - held-out real-commit validation (if a gold file is given)

stdlib only; reads local files; downloads nothing. See sources/BUILD_FRIDA_DATASET.md.
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional

from member2.dataset.sources import frida_corpus, frida_faults, frida_gold

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "dataset_frida_repair.jsonl")
DEFAULT_GOLD_OUT = os.path.join(HERE, "dataset_frida_repair.gold.jsonl")


def build(corpus_dirs: Optional[list[tuple[str, str]]] = None,
          gold_log: Optional[tuple[str, str]] = None,
          out_path: str = DEFAULT_OUT,
          gold_out: str = DEFAULT_GOLD_OUT) -> dict[str, Any]:
    scripts = frida_corpus.load_corpus(owapp_free_dirs=corpus_dirs, include_templates=True)
    train = frida_faults.build_repair_examples(scripts)
    with open(out_path, "w", encoding="utf-8") as f:
        for ex in train:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")

    by_fault: dict[str, int] = {}
    for ex in train:
        by_fault[ex["fault_class"]] = by_fault.get(ex["fault_class"], 0) + 1

    result: dict[str, Any] = {
        "train": {"count": len(train), "path": out_path, "scripts": len(scripts), "by_fault": by_fault},
    }

    if gold_log:
        log_path, source = gold_log
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            gold = frida_gold.parse_git_log(f.read(), source)
        with open(gold_out, "w", encoding="utf-8") as f:
            for ex in gold:
                f.write(json.dumps(ex, ensure_ascii=False) + "\n")
        result["gold"] = {"count": len(gold), "path": gold_out}
    return result


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Build the Frida error-driven repair dataset")
    ap.add_argument("--corpus-dir", action="append", default=[], metavar="PATH::LABEL",
                    help='extra real Frida corpus dir, as PATH::LABEL (repeatable)')
    ap.add_argument("--gold-log", default=None, metavar="FILE::LABEL",
                    help='`git log -p` output file for the real-commit gold set, as FILE::LABEL')
    ap.add_argument("-o", "--out", default=DEFAULT_OUT)
    ap.add_argument("--gold-out", default=DEFAULT_GOLD_OUT)
    args = ap.parse_args()

    dirs = []
    for spec in args.corpus_dir:
        path, _, label = spec.partition("::")
        dirs.append((path, label or path))
    gl = None
    if args.gold_log:
        path, _, label = args.gold_log.partition("::")
        gl = (path, label or path)

    res = build(corpus_dirs=dirs or None, gold_log=gl, out_path=args.out, gold_out=args.gold_out)
    print(json.dumps(res, indent=2))
