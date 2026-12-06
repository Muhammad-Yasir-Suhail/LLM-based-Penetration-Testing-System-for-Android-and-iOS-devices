"""Model-quality evaluation on the held-out set: BASE vs FINE-TUNED (Step 5b).

Complements ``recon_eval`` (which scores detection) by scoring the *generated answer*
for each held-out finding on objective, automatic checks:

  - owasp_ok       : the correct OWASP MASVS control is cited
  - frida_ok       : a Frida hook is produced (``Java.perform`` / a ```javascript block)
  - remediation_ok : a remediation section / second code block is produced
  - grounded_ok    : the finding's real class/name/URI is referenced (not hallucinated)
  - overall        : all of the above

For SECURE (negative) findings the checks flip to restraint:
  - verdict_ok        : the answer says it's secure / no action
  - no_false_exploit  : it does NOT fabricate an exploit hook
  - grounded_ok, overall

Run it against two Ollama models - your fine-tuned ``pentest-qwen`` and a base
``qwen2.5-coder:3b`` - to produce the comparison table examiners want. Scoring itself
is pure and offline-testable; only querying a model needs a server.

CLI:
    python -m member2.eval.model_eval --eval dataset/dataset_ast_hooks.eval.jsonl \
        --model pentest-qwen --base-model qwen2.5-coder:3b --host $OLLAMA_HOST
    python -m member2.eval.model_eval --gold     # sanity: score the dataset's own answers (~1.0)
    python -m member2.eval.model_eval --mock     # smoke-run with the offline stub
"""

from __future__ import annotations

import json
import os
from typing import Any

from member2.rag.prompt_builder import PromptBuilder
from member2.serve.ollama_client import OllamaClient, analyse_finding

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_EVAL = os.path.join(HERE, "..", "dataset", "dataset_ast_hooks.eval.jsonl")


def _primary_identifier(finding: dict[str, Any]) -> str:
    for k in ("class", "name", "authority", "url", "method"):
        v = finding.get(k)
        if v:
            return str(v)
    return ""


def score_answer(answer: str, finding: dict[str, Any], expected: dict[str, Any]) -> dict[str, bool]:
    """Objective, deterministic scoring of one model answer. Pure - no I/O."""
    a = answer or ""
    low = a.lower()
    expected = expected or {}
    secure = expected.get("verdict") == "secure"
    ident = _primary_identifier(finding)
    grounded = (ident in a) if ident else True

    scores: dict[str, bool] = {"owasp_ok": bool(expected.get("owasp")) and expected["owasp"] in a}
    if secure:
        scores["verdict_ok"] = any(t in low for t in ("secure", "no exploit", "no action", "already"))
        scores["no_false_exploit"] = "java.perform" not in low
        scores["grounded_ok"] = grounded
    else:
        scores["frida_ok"] = ("java.perform" in low) or ("```javascript" in low) or ("frida hook" in low)
        scores["remediation_ok"] = ("remediation" in low) or (a.count("```") >= 2)
        scores["grounded_ok"] = grounded
    scores["overall"] = all(scores.values())
    return scores


def load_eval(path: str = DEFAULT_EVAL) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def aggregate(per_example: list[dict[str, bool]]) -> dict[str, Any]:
    if not per_example:
        return {"n": 0}
    keys = sorted({k for s in per_example for k in s})
    agg: dict[str, Any] = {k: round(sum(1 for s in per_example if s.get(k)) / len(per_example), 3) for k in keys}
    agg["n"] = len(per_example)
    return agg


def _answer_for(row: dict[str, Any], client: OllamaClient | None, builder: PromptBuilder,
                mock: bool, gold: bool) -> str:
    if gold:  # score the dataset's own reference answer (sanity upper bound)
        return row["messages"][2]["content"]
    return analyse_finding(row["input"], client=client, builder=builder, mock=mock)["answer"]


def evaluate_model(rows: list[dict[str, Any]], client: OllamaClient | None = None,
                   mock: bool = False, gold: bool = False,
                   builder: PromptBuilder | None = None) -> dict[str, Any]:
    builder = builder or PromptBuilder()
    per = [score_answer(_answer_for(r, client, builder, mock, gold), r["input"], r.get("output", {}))
           for r in rows]
    return aggregate(per)


def compare(rows: list[dict[str, Any]], host: str, finetuned_model: str, base_model: str | None,
            mock: bool = False, gold: bool = False) -> dict[str, Any]:
    builder = PromptBuilder()
    out: dict[str, Any] = {}
    if gold:
        out["gold"] = evaluate_model(rows, None, mock=False, gold=True, builder=builder)
    ft_client = None if (mock or gold) else OllamaClient(host, finetuned_model)
    out["fine_tuned"] = evaluate_model(rows, ft_client, mock=mock, gold=False, builder=builder)
    if base_model:
        base_client = None if mock else OllamaClient(host, base_model)
        out["base"] = evaluate_model(rows, base_client, mock=mock, gold=False, builder=builder)
    return out


def _print_table(results: dict[str, Any]) -> None:
    cols = [c for c in ("base", "fine_tuned", "gold") if c in results]
    metrics = sorted({m for c in cols for m in results[c] if m != "n"})
    width = 18
    print("\n" + "metric".ljust(width) + "".join(c.ljust(14) for c in cols))
    print("-" * (width + 14 * len(cols)))
    for m in metrics:
        row = m.ljust(width) + "".join((f"{results[c].get(m, 0):.3f}").ljust(14) for c in cols)
        print(row)
    print("n".ljust(width) + "".join(str(results[c].get("n", 0)).ljust(14) for c in cols))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Score model answers on the held-out eval set (base vs fine-tuned)")
    ap.add_argument("--eval", default=DEFAULT_EVAL, help="held-out eval jsonl")
    ap.add_argument("--host", default=os.environ.get("OLLAMA_HOST", "http://localhost:11434"))
    ap.add_argument("--model", default="pentest-qwen", help="the fine-tuned model name")
    ap.add_argument("--base-model", default=None, help="a base model to compare, e.g. qwen2.5-coder:3b")
    ap.add_argument("--mock", action="store_true", help="offline: use the deterministic stub answer")
    ap.add_argument("--gold", action="store_true", help="score the dataset's own reference answers (sanity)")
    args = ap.parse_args()

    rows = load_eval(args.eval)
    print(f"Held-out eval examples: {len(rows)}  ({args.eval})")
    results = compare(rows, args.host, args.model, args.base_model, mock=args.mock, gold=args.gold)
    _print_table(results)
    print("\nJSON:", json.dumps(results))
