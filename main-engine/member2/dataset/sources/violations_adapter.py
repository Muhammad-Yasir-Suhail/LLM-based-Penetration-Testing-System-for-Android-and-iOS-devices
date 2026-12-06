"""Adapter for the Android security-best-practice violation -> fix dataset.

Source (cite this):
    E. Braconaro and E. Losiouk, "A Dataset for Evaluating LLMs Vulnerability Repair
    Performance in Android Applications", CODASPY 2025. DOI 10.1145/3714393.3726486.
    Artifact: https://github.com/elis-git/llm_evaluation_on_android_violations

The artifact ships ``dataset.csv`` with the real columns:
    _id, rule, language, vulnerable_snippet, ground_truths
- ``rule``               : integer id of the violated Android Security Best Practice.
- ``language``           : "java" or "xml".
- ``vulnerable_snippet`` : the real vulnerable code; lines are prefixed "N: ".
- ``ground_truths``      : the real, human-written fixed code.

These are genuine *code-repair* pairs, so we emit them as a **repair task** - given the
vulnerable snippet, produce the corrected code - rather than inventing a Frida hook the
dataset does not contain. Every example carries ``source`` provenance and the original
``rule``/``_id`` so the dataset is fully traceable.

This module is stdlib-only and reads a **local** copy of ``dataset.csv`` (you clone the
repo yourself - see BUILD_REAL_DATASET.md). It downloads nothing.
"""

from __future__ import annotations

import csv
import os
import re
from typing import Any, Iterable

SOURCE = "llm_repair_dataset:elis-git/llm_evaluation_on_android_violations (Braconaro & Losiouk, CODASPY 2025)"

REPAIR_SYSTEM_PROMPT = (
    "You are the Main Engine's Android remediation assistant. Given a vulnerable Android "
    "code snippet that violates an Android security best practice, rewrite it to fix the "
    "vulnerability while preserving behaviour. Output only the corrected code. Do not "
    "introduce identifiers that are not implied by the snippet."
)

# Best-effort rule -> (short name, OWASP MASVS control). The dataset's rule ids follow the
# Android "Security best practices" page; only a few are named in the artifact README, and
# the id range exceeds 18, so unmapped rules fall back to a general code bucket. This map is
# intentionally editable - refine it from the Android guidelines for your write-up.
RULE_MAP: dict[int, tuple[str, str]] = {
    1: ("Use an intent chooser / defer to other apps safely", "MASVS-PLATFORM-1"),
    3: ("Harden the Android manifest configuration", "MASVS-PLATFORM-1"),
    4: ("Use intents to defer permissions", "MASVS-PLATFORM-1"),
    5: ("Apply signature-based permissions", "MASVS-PLATFORM-1"),
    23: ("Restrict broadcast access", "MASVS-PLATFORM-1"),
}
DEFAULT_RULE = ("Android security best-practice violation", "MASVS-CODE-1")

_LINE_PREFIX = re.compile(r"(?m)^\s*\d+:\s?")


def strip_line_numbers(snippet: str) -> str:
    """Remove the leading ``N: `` line-number prefixes the dataset adds to snippets."""
    return _LINE_PREFIX.sub("", snippet or "").strip("\n")


def rule_info(rule: int) -> tuple[str, str]:
    return RULE_MAP.get(rule, DEFAULT_RULE)


def _to_example(row: dict[str, str], keep_line_numbers: bool = False) -> dict[str, Any]:
    rule_raw = (row.get("rule") or "").strip()
    try:
        rule = int(rule_raw)
    except ValueError:
        rule = -1
    name, owasp = rule_info(rule)
    language = (row.get("language") or "").strip().lower() or "java"
    vuln = row.get("vulnerable_snippet") or ""
    if not keep_line_numbers:
        vuln = strip_line_numbers(vuln)
    fix = (row.get("ground_truths") or "").strip("\n")

    instruction = (
        f"The following Android {language.upper()} snippet violates Android security "
        f"best-practice rule {rule} ({name}). Rewrite it to fix the vulnerability."
    )
    user = f"{instruction}\n\n```{language}\n{vuln}\n```"
    assistant = f"Fixed {language.upper()} ({owasp}):\n\n```{language}\n{fix}\n```"
    return {
        "category": f"best_practice_rule_{rule}",
        "owasp": owasp,
        "task": "repair",
        "source": SOURCE,
        "source_id": (row.get("_id") or "").strip(),
        "instruction": instruction,
        "input": {
            "rule": rule,
            "rule_name": name,
            "language": language,
            "vulnerable_snippet": vuln,
        },
        "output": {"remediation": fix, "owasp": owasp, "rule": rule},
        "messages": [
            {"role": "system", "content": REPAIR_SYSTEM_PROMPT},
            {"role": "user", "content": user},
            {"role": "assistant", "content": assistant},
        ],
    }


def iter_examples(csv_path: str, keep_line_numbers: bool = False) -> Iterable[dict[str, Any]]:
    """Yield one training example per row of the dataset's ``dataset.csv``."""
    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)  # handles quoted, multiline fields per RFC 4180
        expected = {"_id", "rule", "language", "vulnerable_snippet", "ground_truths"}
        missing = expected - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{csv_path} is missing expected columns: {sorted(missing)}")
        for row in reader:
            if not (row.get("ground_truths") or "").strip():
                continue  # skip rows without a fix
            yield _to_example(row, keep_line_numbers=keep_line_numbers)


def load_examples(csv_path: str, keep_line_numbers: bool = False) -> list[dict[str, Any]]:
    return list(iter_examples(csv_path, keep_line_numbers=keep_line_numbers))


if __name__ == "__main__":
    import argparse
    import json

    ap = argparse.ArgumentParser(description="Convert the violation->fix dataset.csv into repair examples")
    ap.add_argument("csv_path", help="path to the cloned repo's dataset.csv")
    ap.add_argument("-o", "--out", default=None, help="output jsonl (default: stdout count only)")
    ap.add_argument("--keep-line-numbers", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(args.csv_path):
        raise SystemExit(f"not found: {args.csv_path} (clone the artifact repo first - see BUILD_REAL_DATASET.md)")

    rows = load_examples(args.csv_path, keep_line_numbers=args.keep_line_numbers)
    by_rule: dict[int, int] = {}
    for ex in rows:
        by_rule[ex["input"]["rule"]] = by_rule.get(ex["input"]["rule"], 0) + 1
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            for ex in rows:
                f.write(json.dumps(ex, ensure_ascii=False) + "\n")
        print(f"Wrote {len(rows)} repair examples -> {args.out}")
    else:
        print(f"Parsed {len(rows)} repair examples")
    print("by rule:", json.dumps(by_rule, sort_keys=True))
