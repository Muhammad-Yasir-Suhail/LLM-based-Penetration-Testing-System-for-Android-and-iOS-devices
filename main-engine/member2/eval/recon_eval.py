"""Phase 1 Reconnaissance Evaluation.

Step 5 of Member 2 (feature/finetune-ptg-eval).

Scores a generated ``app_schema.json`` (Member 1's static parser output) against a curated
ground-truth answer key, using Precision, Recall, F1 and Jaccard similarity, overall and
per finding-category. The benchmark apps are InsecureBankv2 and AndroGoat.

Each finding is reduced to a canonical *signature* (category + the stable identifying
fields) so prediction and ground truth compare as sets:
    true positive  = signature in both
    false positive = predicted but not in ground truth
    false negative = in ground truth but not predicted

Runs offline on JSON files; no model, emulator, or network.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))


# -- signature extraction ---------------------------------------------------
def _sig_for(category: str, item: dict[str, Any]) -> str | None:
    """Canonical identifier for one finding, shared by prediction and ground truth."""
    if category == "hardcoded_secrets":
        return f"{item.get('class')}.{item.get('name')}"
    if category == "crypto_misuse":
        mode = item.get("mode")
        return f"{item.get('class')}:{item.get('algorithm')}" + (f"/{mode}" if mode else "")
    if category == "sensitive_storage":
        return f"{item.get('class')}:{item.get('store')}"
    if category == "javascript_interfaces":
        return f"{item.get('class')}:{item.get('interface_name')}"
    if category in ("ssl_trustmanagers", "root_detection", "cleartext_endpoints", "webviews"):
        return item.get("class")
    if category == "content_provider":
        return item.get("authority")
    if category == "exported_components":
        return item.get("name")
    return item.get("class") or item.get("name")


def predicted_signatures(app_schema: dict[str, Any]) -> set[tuple[str, str]]:
    """Flatten an app_schema into a set of (category, signature) pairs."""
    sigs: set[tuple[str, str]] = set()
    for category, items in (app_schema.get("findings", {}) or {}).items():
        for item in items or []:
            s = _sig_for(category, item)
            if s:
                sigs.add((category, s))
    for cp in app_schema.get("content_providers", []) or []:
        if cp.get("exported"):
            s = _sig_for("content_provider", cp)
            if s:
                sigs.add(("content_provider", s))
    for comp in app_schema.get("exported_components", []) or []:
        if comp.get("exported"):
            s = _sig_for("exported_components", comp)
            if s:
                sigs.add(("exported_components", s))
    return sigs


def truth_signatures(truth: dict[str, Any]) -> set[tuple[str, str]]:
    return {(f["category"], f["signature"]) for f in truth.get("findings", [])}


# -- metrics ----------------------------------------------------------------
def _prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    jaccard = tp / (tp + fp + fn) if (tp + fp + fn) else 0.0
    return {
        "tp": tp, "fp": fp, "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "jaccard": round(jaccard, 4),
    }


@dataclass
class EvalResult:
    app: str
    benchmark: str
    overall: dict[str, float]
    per_category: dict[str, dict[str, float]]
    false_positives: list[str] = field(default_factory=list)
    false_negatives: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "app": self.app,
            "benchmark": self.benchmark,
            "overall": self.overall,
            "per_category": self.per_category,
            "false_positives": self.false_positives,
            "false_negatives": self.false_negatives,
        }


def evaluate(app_schema: dict[str, Any], truth: dict[str, Any]) -> EvalResult:
    pred = predicted_signatures(app_schema)
    gold = truth_signatures(truth)

    tp_set = pred & gold
    fp_set = pred - gold
    fn_set = gold - pred

    categories = sorted({c for c, _ in (pred | gold)})
    per_cat: dict[str, dict[str, float]] = {}
    for c in categories:
        p = {s for cc, s in pred if cc == c}
        g = {s for cc, s in gold if cc == c}
        per_cat[c] = _prf(len(p & g), len(p - g), len(g - p))

    overall = _prf(len(tp_set), len(fp_set), len(fn_set))
    return EvalResult(
        app=truth.get("app", app_schema.get("app", {}).get("package_name", "unknown")),
        benchmark=truth.get("benchmark", ""),
        overall=overall,
        per_category=per_cat,
        false_positives=[f"{c}::{s}" for c, s in sorted(fp_set)],
        false_negatives=[f"{c}::{s}" for c, s in sorted(fn_set)],
    )


def evaluate_files(schema_path: str, truth_path: str) -> EvalResult:
    with open(schema_path, "r", encoding="utf-8") as f:
        schema = json.load(f)
    with open(truth_path, "r", encoding="utf-8") as f:
        truth = json.load(f)
    return evaluate(schema, truth)


# -- benchmark suite --------------------------------------------------------
BENCHMARKS = [
    {
        "name": "InsecureBankv2",
        "schema": os.path.join(HERE, "..", "interfaces", "samples", "insecurebankv2.app_schema.json"),
        "truth": os.path.join(HERE, "ground_truth", "insecurebankv2.truth.json"),
    },
    {
        "name": "AndroGoat",
        "schema": os.path.join(HERE, "..", "interfaces", "samples", "androgoat.app_schema.json"),
        "truth": os.path.join(HERE, "ground_truth", "androgoat.truth.json"),
    },
]


def run_suite() -> dict[str, Any]:
    results = [evaluate_files(b["schema"], b["truth"]).to_dict() for b in BENCHMARKS]
    # macro average of the overall metrics across benchmarks
    keys = ("precision", "recall", "f1", "jaccard")
    macro = {k: round(sum(r["overall"][k] for r in results) / len(results), 4) for k in keys}
    return {"benchmarks": results, "macro_average": macro}


def _print_result(r: dict[str, Any]) -> None:
    o = r["overall"]
    print(f"\n=== {r['benchmark']} ({r['app']}) ===")
    print(f"  Precision {o['precision']:.3f} | Recall {o['recall']:.3f} | F1 {o['f1']:.3f} | "
          f"Jaccard {o['jaccard']:.3f}  (TP {o['tp']}, FP {o['fp']}, FN {o['fn']})")
    if r["false_positives"]:
        print("  False positives:", ", ".join(r["false_positives"]))
    if r["false_negatives"]:
        print("  False negatives:", ", ".join(r["false_negatives"]))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Phase 1 Recon evaluation (Precision/Recall/Jaccard)")
    ap.add_argument("--schema", help="app_schema.json to score (optional; omit to run the built-in suite)")
    ap.add_argument("--truth", help="ground-truth answer key for --schema")
    ap.add_argument("-o", "--out", help="write the full report JSON here")
    args = ap.parse_args()

    if args.schema and args.truth:
        report = {"benchmarks": [evaluate_files(args.schema, args.truth).to_dict()]}
        report["macro_average"] = report["benchmarks"][0]["overall"]
    else:
        report = run_suite()

    for r in report["benchmarks"]:
        _print_result(r)
    m = report["macro_average"]
    print(f"\nMACRO AVERAGE | Precision {m['precision']:.3f} | Recall {m['recall']:.3f} | "
          f"F1 {m['f1']:.3f} | Jaccard {m['jaccard']:.3f}")

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(f"\nReport written to {args.out}")
