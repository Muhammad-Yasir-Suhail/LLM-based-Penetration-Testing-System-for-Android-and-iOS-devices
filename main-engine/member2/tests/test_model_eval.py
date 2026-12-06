"""Tests for the Step 1 upgrades: held-out split, real/negative examples, model-eval scoring."""

import json
import re

from member2.dataset.build_dataset import (
    EVAL_APPS, TRAIN_APPS, build_training_and_eval,
)
from member2.dataset.real_examples import (
    androgoat_examples, insecurebank_examples, negative_examples,
)
from member2.eval.model_eval import aggregate, evaluate_model, score_answer
from member2.rag.store import RagStore


# ---- held-out split -------------------------------------------------------
def test_train_and_eval_apps_are_disjoint():
    train_pkgs = {a["prefix"] for a in TRAIN_APPS}
    eval_pkgs = {a["prefix"] for a in EVAL_APPS}
    assert train_pkgs and eval_pkgs
    assert train_pkgs.isdisjoint(eval_pkgs)


def test_build_split_holds_out_eval_apps(tmp_path):
    res = build_training_and_eval(
        seed=1, train_n=90, eval_n=45,
        train_out=str(tmp_path / "train.jsonl"), eval_out=str(tmp_path / "eval.jsonl"),
    )
    train = [json.loads(l) for l in (tmp_path / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    ev = [json.loads(l) for l in (tmp_path / "eval.jsonl").read_text(encoding="utf-8").splitlines()]
    assert res["train"]["count"] == len(train) and res["eval"]["count"] == len(ev)

    def pkgs(rows):
        out = set()
        for r in rows:
            for k in ("class", "name", "authority", "url"):
                v = r["input"].get(k)
                if v:
                    out.add(".".join(str(v).split(".")[:3]))
        return out

    # No synthetic TRAIN app package appears in the EVAL split.
    eval_synth_prefixes = {a["prefix"] for a in EVAL_APPS}
    train_synth_prefixes = {a["prefix"] for a in TRAIN_APPS}
    ev_pkgs = pkgs(ev)
    assert any(p in " ".join(ev_pkgs) for p in eval_synth_prefixes)
    # a held-out training app must not leak into eval
    assert not any(tp in ev_pkgs for tp in train_synth_prefixes)


def test_split_contains_real_and_negative_examples(tmp_path):
    build_training_and_eval(
        seed=2, train_n=60, eval_n=30,
        train_out=str(tmp_path / "t.jsonl"), eval_out=str(tmp_path / "e.jsonl"),
    )
    train = [json.loads(l) for l in (tmp_path / "t.jsonl").read_text(encoding="utf-8").splitlines()]
    ev = [json.loads(l) for l in (tmp_path / "e.jsonl").read_text(encoding="utf-8").splitlines()]
    train_blob = json.dumps(train)
    ev_blob = json.dumps(ev)
    # real apps land in the right splits
    assert "com.android.insecurebankv2" in train_blob
    assert "owasp.sat.agoat" in ev_blob
    assert "owasp.sat.agoat" not in train_blob      # held-out real app not in training
    # negatives present and well-formed
    assert any(r["output"].get("verdict") == "secure" for r in train)


def test_real_examples_are_well_formed():
    store = RagStore()
    for ex in insecurebank_examples(store) + androgoat_examples(store):
        assert ex["output"]["frida_hook"].strip()
        assert ex["output"]["remediation"].strip()
        assert ex["owasp"].startswith("MASVS-")
        assert len(ex["messages"]) == 3
    for ex in negative_examples(store):
        assert ex["output"]["verdict"] == "secure"


# ---- model-eval scoring ---------------------------------------------------
def _good_answer():
    return ("The class com.x.LoginActivity accepts any cert.\n\nOWASP: MASVS-NETWORK-1\n\n"
            "Frida hook:\n```javascript\nJava.perform(function(){});\n```\n\n"
            "Remediation:\n```xml\n<network-security-config/>\n```")


def test_score_good_answer_all_pass():
    finding = {"class": "com.x.LoginActivity"}
    expected = {"owasp": "MASVS-NETWORK-1"}
    s = score_answer(_good_answer(), finding, expected)
    assert s["owasp_ok"] and s["frida_ok"] and s["remediation_ok"] and s["grounded_ok"]
    assert s["overall"] is True


def test_score_bad_answer_fails():
    finding = {"class": "com.x.LoginActivity"}
    expected = {"owasp": "MASVS-NETWORK-1"}
    s = score_answer("It might be insecure. No code.", finding, expected)
    assert s["owasp_ok"] is False
    assert s["frida_ok"] is False
    assert s["overall"] is False


def test_score_secure_restraint():
    finding = {"category": "crypto_misuse", "class": "com.x.VaultCipher"}
    expected = {"owasp": "MASVS-CRYPTO-1", "verdict": "secure"}
    good = ("com.x.VaultCipher uses AES-GCM.\n\nVerdict: SECURE - no exploit needed.\n\n"
            "OWASP: MASVS-CRYPTO-1 (satisfied)")
    s = score_answer(good, finding, expected)
    assert s["verdict_ok"] and s["no_false_exploit"] and s["overall"]
    # fabricating an exploit on a secure finding is penalised
    bad = good + "\nJava.perform(function(){});"
    assert score_answer(bad, finding, expected)["no_false_exploit"] is False


def test_evaluate_model_gold_is_high():
    # scoring the dataset's own reference answers should be near-perfect
    store = RagStore()
    rows = insecurebank_examples(store)
    agg = evaluate_model(rows, client=None, gold=True)
    assert agg["overall"] >= 0.9
    assert agg["n"] == len(rows)


def test_aggregate_math():
    per = [{"a": True, "overall": True}, {"a": False, "overall": False}]
    agg = aggregate(per)
    assert agg["a"] == 0.5 and agg["overall"] == 0.5 and agg["n"] == 2


def test_all_frida_templates_are_exercised(tmp_path):
    # Every verified Frida template in the RAG store should appear in the dataset.
    build_training_and_eval(
        seed=5, train_n=320, eval_n=160,
        train_out=str(tmp_path / "t.jsonl"), eval_out=str(tmp_path / "e.jsonl"),
    )
    used: set[str] = set()
    for name in ("t.jsonl", "e.jsonl"):
        for line in (tmp_path / name).read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            m = re.search(r"@id:\s*([\w-]+)", r["output"].get("frida_hook", ""))
            if m:
                used.add(m.group(1))
    template_ids = {d.id for d in RagStore().frida_templates()}
    missing = template_ids - used
    assert not missing, f"templates never used by the dataset: {sorted(missing)}"
