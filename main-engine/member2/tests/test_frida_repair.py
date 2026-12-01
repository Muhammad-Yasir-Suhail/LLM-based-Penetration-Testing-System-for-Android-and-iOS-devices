"""Tests for the Frida error-driven repair dataset (fault injection + real-commit gold)."""

import json

from member2.dataset import build_frida_repair_dataset
from member2.dataset.sources import frida_corpus, frida_faults, frida_gold

CORRECT = (
    "Java.perform(function () {\n"
    "  var X = Java.use('com.app.CryptoHelper');\n"
    "  X.doFinal.overload('[B').implementation = function (b) {\n"
    "    console.log('called');\n"
    "    return this.doFinal(b);\n"
    "  };\n"
    "});"
)


def test_each_fault_breaks_the_script():
    ex = frida_faults.repair_examples_for_script("t1", CORRECT, "test")
    faults = {e["fault_class"] for e in ex}
    # overload, class-not-found, drop-perform and bracket all apply to this script
    assert {"ambiguous_overload", "class_not_found", "missing_java_perform", "syntax_unbalanced_brace"} <= faults
    for e in ex:
        assert e["input"]["broken_script"].strip() != CORRECT.strip()   # actually broken
        assert e["output"]["fixed_script"].strip() == CORRECT.strip()   # target is the real script
        assert e["input"]["error"]                                      # carries an error
        assert [m["role"] for m in e["messages"]] == ["system", "user", "assistant"]
        assert "```javascript" in e["messages"][2]["content"]


def test_classnotfound_names_the_broken_class():
    ex = frida_faults.repair_examples_for_script("t1", CORRECT, "test")
    cnf = [e for e in ex if e["fault_class"] == "class_not_found"][0]
    assert "com.app.CryptoHelperX" in cnf["input"]["broken_script"]
    assert "ClassNotFoundException" in cnf["input"]["error"]


def test_removed_api_fault_applies_when_present():
    code = "var p = Module.getExportByName('libc.so', 'open');"
    ex = frida_faults.repair_examples_for_script("t2", code, "test")
    rem = [e for e in ex if e["fault_class"] == "removed_api_find_export"]
    assert rem, "expected the removed-API fault to apply"
    assert "Module.findExportByName" in rem[0]["input"]["broken_script"]
    assert rem[0]["output"]["fixed_script"] == code.strip()


def test_corpus_templates_load():
    scripts = frida_corpus.load_templates()
    assert len(scripts) >= 16
    assert all(s["code"] and s["id"] for s in scripts)


def test_build_from_templates(tmp_path):
    out = tmp_path / "frida.jsonl"
    res = build_frida_repair_dataset.build(out_path=str(out), gold_out=str(tmp_path / "g.jsonl"))
    assert res["train"]["count"] > 0
    assert res["train"]["scripts"] >= 16
    rows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()]
    assert all(r["task"] == "frida_repair" for r in rows)
    assert all(r["method"] == "fault_injection" for r in rows)
    assert all(r["source"] for r in rows)
    # several distinct fault classes exercised
    assert len({r["fault_class"] for r in rows}) >= 3


def test_gold_miner_parses_real_diff():
    log = (
        "commit 0123456789ab\n"
        "Author: Dev <d@x>\n"
        "Date:   Mon Jan 1 00:00:00 2024 +0000\n\n"
        "    fix: wrap hook in Java.perform to stop VM-not-attached error\n\n"
        "diff --git a/ssl.js b/ssl.js\n"
        "index 111..222 100644\n"
        "--- a/ssl.js\n"
        "+++ b/ssl.js\n"
        "@@ -1,3 +1,3 @@\n"
        "-var X = Java.use('A');\n"
        "+Java.perform(function(){ var X = Java.use('A'); });\n"
        " // end\n"
    )
    pairs = frida_gold.parse_git_log(log, "test/repo (MIT)")
    assert len(pairs) == 1
    p = pairs[0]
    assert p["method"] == "mined_git_commit"
    assert "Java.use('A')" in p["input"]["broken_script"]
    assert "Java.perform" in p["output"]["fixed_script"]
    assert p["output"]["fixed_script"] != p["input"]["broken_script"]


def test_gold_miner_skips_non_fix_commits():
    log = (
        "commit abcdef012345\n"
        "    docs: update README\n\n"
        "diff --git a/a.js b/a.js\n"
        "@@ -1 +1 @@\n"
        "-var a=1;\n"
        "+var a=2;\n"
    )
    assert frida_gold.parse_git_log(log, "x") == []
