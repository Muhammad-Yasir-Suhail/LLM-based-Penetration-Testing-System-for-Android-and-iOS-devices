"""Tests for the fine-tuning dataset builder (Step 1)."""

import json

from member2.dataset.build_dataset import GENERATORS, build


def test_build_reaches_target_and_is_balanced(tmp_path):
    out = tmp_path / "ds.jsonl"
    res = build(n_target=180, seed=7, out_path=str(out))
    assert res["count"] == 180
    # every category represented
    assert set(res["by_category"]) == set(GENERATORS)
    # reasonably balanced (round-robin), no category wildly over-represented
    counts = list(res["by_category"].values())
    assert max(counts) - min(counts) <= 5


def test_rows_are_valid_training_examples(tmp_path):
    out = tmp_path / "ds.jsonl"
    build(n_target=90, seed=7, out_path=str(out))
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert rows
    for r in rows:
        assert len(r["messages"]) == 3
        assert [m["role"] for m in r["messages"]] == ["system", "user", "assistant"]
        # grounded output: a Frida hook and a remediation present
        assert r["output"]["frida_hook"].strip()
        assert r["output"]["remediation"].strip()
        assert r["owasp"].startswith("MASVS-")
        # the assistant message embeds the hook and the OWASP tag
        assistant = r["messages"][2]["content"]
        assert "Frida hook" in assistant and r["owasp"] in assistant


def test_dataset_is_reproducible(tmp_path):
    a = build(n_target=60, seed=42, out_path=str(tmp_path / "a.jsonl"))
    b = build(n_target=60, seed=42, out_path=str(tmp_path / "b.jsonl"))
    assert (tmp_path / "a.jsonl").read_text(encoding="utf-8") == (tmp_path / "b.jsonl").read_text(encoding="utf-8")
    assert a["by_category"] == b["by_category"]


def test_variety_many_distinct_findings(tmp_path):
    out = tmp_path / "ds.jsonl"
    build(n_target=200, seed=3, out_path=str(out))
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    distinct = {json.dumps(r["input"], sort_keys=True) for r in rows}
    # not near-duplicate rows
    assert len(distinct) >= 120
