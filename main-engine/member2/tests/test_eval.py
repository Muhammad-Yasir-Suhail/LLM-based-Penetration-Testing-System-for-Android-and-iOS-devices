"""Tests for the Phase 1 Recon evaluation (Step 5)."""

from member2.eval.recon_eval import (
    _prf,
    _sig_for,
    evaluate_files,
    predicted_signatures,
    run_suite,
    BENCHMARKS,
)


def test_prf_math():
    m = _prf(tp=8, fp=2, fn=2)
    assert m["precision"] == 0.8
    assert m["recall"] == 0.8
    assert round(m["jaccard"], 3) == round(8 / 12, 3)


def test_perfect_match_is_one():
    m = _prf(tp=5, fp=0, fn=0)
    assert m["precision"] == 1.0 and m["recall"] == 1.0 and m["jaccard"] == 1.0


def test_signature_functions():
    assert _sig_for("hardcoded_secrets", {"class": "A", "name": "k"}) == "A.k"
    assert _sig_for("crypto_misuse", {"class": "C", "algorithm": "AES", "mode": "ECB"}) == "C:AES/ECB"
    assert _sig_for("content_provider", {"authority": "auth"}) == "auth"
    assert _sig_for("exported_components", {"name": "N"}) == "N"


def test_predicted_signatures_include_exported_and_providers():
    import json, os
    schema_path = BENCHMARKS[0]["schema"]
    with open(schema_path, "r", encoding="utf-8") as f:
        schema = json.load(f)
    sigs = predicted_signatures(schema)
    cats = {c for c, _ in sigs}
    assert "exported_components" in cats
    assert "content_provider" in cats
    assert ("ssl_trustmanagers", "com.android.insecurebankv2.DoLogin") in sigs


def test_insecurebank_benchmark_numbers():
    r = evaluate_files(BENCHMARKS[0]["schema"], BENCHMARKS[0]["truth"]).to_dict()
    o = r["overall"]
    # designed answer key: one FP (superAdminPin) and one FN (File logging)
    assert o["tp"] == 13 and o["fp"] == 1 and o["fn"] == 1
    assert 0.9 <= o["precision"] <= 0.95
    assert 0.9 <= o["recall"] <= 0.95
    assert any("superAdminPin" in fp for fp in r["false_positives"])
    assert any("PostLogin:File" in fn for fn in r["false_negatives"])


def test_suite_runs_and_macro_averages():
    report = run_suite()
    assert len(report["benchmarks"]) == 2
    macro = report["macro_average"]
    for k in ("precision", "recall", "f1", "jaccard"):
        assert 0.8 <= macro[k] <= 1.0
