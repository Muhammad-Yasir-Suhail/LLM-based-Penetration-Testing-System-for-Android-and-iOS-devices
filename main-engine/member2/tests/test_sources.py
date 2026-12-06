"""Tests for the real-dataset source adapters (violations CSV + OWApp enumerator)."""

import json
import os

from member2.dataset import build_real_dataset
from member2.dataset.sources import owapp_adapter, violations_adapter

# A fixture mirroring the real dataset.csv schema: quoted multiline fields, line-numbered
# snippets, doubled quotes, java + xml rows. (Content is illustrative, not copied.)
FIXTURE_CSV = (
    '_id,rule,language,vulnerable_snippet,ground_truths\n'
    '653697ad54f49bf07acf90dc,1,java,'
    '"1: void send() {\n2:   startActivity(i);\n3: }",'
    '"void send() {\n  startActivity(Intent.createChooser(i, null));\n}"\n'
    '653697ad54f49bf07acf90dd,23,java,'
    '"1: sendBroadcast(i);","sendBroadcast(i, ""com.app.PRIV"");"\n'
    '66c7c8914e24f90babca7ee0,7,xml,'
    '"1: <service android:name="".S"" android:exported=""true""/>",'
    '"\n<service android:name="".S"" android:exported=""false""/>"\n'
    '66c7c8914e24f90babca7ee1,99,java,"1: int x = 1;",""\n'  # no fix -> skipped
)


def _write_fixture(tmp_path):
    p = tmp_path / "dataset.csv"
    p.write_text(FIXTURE_CSV, encoding="utf-8")
    return str(p)


def test_violations_parses_multiline_quoted_rows(tmp_path):
    ex = violations_adapter.load_examples(_write_fixture(tmp_path))
    # 4 rows, but the one with an empty fix is skipped -> 3
    assert len(ex) == 3
    first = ex[0]
    assert first["source_id"] == "653697ad54f49bf07acf90dc"
    assert first["input"]["rule"] == 1 and first["input"]["language"] == "java"
    assert first["task"] == "repair"
    assert first["source"].startswith("llm_repair_dataset")
    # line-number prefixes stripped from the vulnerable snippet
    assert "1:" not in first["input"]["vulnerable_snippet"]
    assert "startActivity" in first["input"]["vulnerable_snippet"]
    # the real fix is carried through as remediation + in the assistant message
    assert "createChooser" in first["output"]["remediation"]
    assert first["messages"][2]["content"].strip().endswith("```")
    assert [m["role"] for m in first["messages"]] == ["system", "user", "assistant"]


def test_violations_keep_line_numbers_option(tmp_path):
    ex = violations_adapter.load_examples(_write_fixture(tmp_path), keep_line_numbers=True)
    assert ex[0]["input"]["vulnerable_snippet"].startswith("1:")


def test_rule_mapping_known_and_default():
    assert violations_adapter.rule_info(4)[1] == "MASVS-PLATFORM-1"
    assert violations_adapter.rule_info(23)[0] == "Restrict broadcast access"
    # unmapped rule falls back to the general code bucket, not an error
    assert violations_adapter.rule_info(99) == violations_adapter.DEFAULT_RULE


def test_missing_columns_raise(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b,c\n1,2,3\n", encoding="utf-8")
    try:
        violations_adapter.load_examples(str(bad))
        assert False, "expected ValueError for missing columns"
    except ValueError as e:
        assert "missing expected columns" in str(e)


# ---- OWApp enumerator ----
def test_owapp_lists_apps_and_findings(tmp_path):
    root = tmp_path / "owapp"
    for cat in ("Crypto", "Network"):
        for app in ("App1", "App2"):
            os.makedirs(root / "src" / cat / app, exist_ok=True)
    apps = owapp_adapter.list_apps(str(root))
    assert len(apps) == 4
    assert {a["category"] for a in apps} == {"crypto", "network"}
    findings = owapp_adapter.findings_from_owapp(str(root))  # no analyzer -> placeholders
    assert len(findings) == 4
    assert all(f["needs_analyzer"] for f in findings)
    assert findings[0]["owasp"] in ("MASVS-CRYPTO-1", "MASVS-NETWORK-1")
    assert findings[0]["source"].startswith("owapp:")


def test_build_real_combines_sources(tmp_path):
    csv_path = _write_fixture(tmp_path)
    root = tmp_path / "owapp"
    os.makedirs(root / "src" / "Storage" / "AppX", exist_ok=True)
    out = tmp_path / "real.jsonl"
    res = build_real_dataset.build_real(violations_csv=csv_path, owapp_root=str(root), out_path=str(out))
    assert res["violations_repair_pairs"] == 3
    assert res["owapp_findings"] == 1
    assert res["total"] == 4
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert any(r["task"] == "repair" for r in rows)
    assert any(r["task"] == "finding" for r in rows)
    assert all("source" in r for r in rows)
