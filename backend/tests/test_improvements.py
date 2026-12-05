import copy
import json
from dataclasses import replace
from pathlib import Path
import pytest
from backend.static_engine.ast_parser import parse_source
from backend.static_engine.manifest_parser import parse_manifest
from backend.static_engine.classification import classify
from backend.static_engine.pipeline import extract
from backend.static_engine.schema_exporter import validate_report
from backend.static_engine.config import Config

JAVA = """package sample;
import javax.net.ssl.HostnameVerifier;
import javax.net.ssl.SSLSession;
@Deprecated public class Outer extends Base implements HostnameVerifier {
 private String[] names;
 public Outer(String name) {}
 @Override public boolean verify(String host, SSLSession session) { return true; }
 class Inner { public java.util.List<String> get(int[] indexes, String... labels) { return null; } }
}"""
def test_parser_consistency():
    a=parse_source(JAVA,"Outer.java")
    b=parse_source(JAVA,"Outer.java","tree-sitter")
    def normalize(result):
        return ([(c["name"],c["parents"],c["interfaces"],c["fields"],c["annotations"],c["imports"]) for c in result[0]],
                [(m["owner"],m["signature"],m["return_type"],m["annotations"],m["kind"]) for m in result[1]])
    assert normalize(a)==normalize(b)
    assert a[0][0]["field_declarations"][0]["type"]=="String[]"
    assert len(a[2])==len(b[2])==1
    assert all(m["class_id"] for m in a[1]+b[1])

@pytest.mark.parametrize("parser",[None,"tree-sitter"])
@pytest.mark.parametrize("source,expected",[
 ("class A { boolean verify(String x) { return true; } }",set()),
 ("class A { void checkServerTrusted() {} }",set()),
 ("class A implements HostnameVerifier { boolean verify(String h, SSLSession s) { return true; } }",{"tls_validation"}),
 ("class A implements HostnameVerifier { boolean verify(String h, SSLSession s) { return delegate.verify(h,s); } }",{"tls_validation"}),
 ("class A { WebView view; void f(){ view.setJavaScriptEnabled(true); } }",{"webview_configuration"}),
 ("class A { Object view; void f(){ view.setJavaScriptEnabled(true); } }",set()),
 ("import android.webkit.WebView; class A { void f(){ unresolved.addJavascriptInterface(null); } }",{"webview_configuration"}),
 ("class A { Context c; void f(){ c.openFileOutput(null,0); } }",{"storage_reference"}),
 ("class A { Object c; void f(){ c.openFileOutput(null,0); } }",set()),
 ("class A { @JavascriptInterface void f(){} }",{"webview_interface"}),
 ("class A { @Override void f(){} }",set()),
 ('class A { String apiKey="SYNTHETIC-ONLY-123"; }',{"secret_literal"}),
 ('class A { String passwordPattern="regex-only"; }',set()),
 ('class A { String token="placeholder"; }',set()),
])
def test_context_rules(parser,source,expected):
    r=parse_source(source,"A.java",parser)
    assert {i["type"] for i in r[2]}==expected
    assert "SYNTHETIC-ONLY-123" not in json.dumps(r)

def test_ambiguous_confidence():
    r=parse_source("import android.webkit.WebView; class A { void f(){ v.setJavaScriptEnabled(true); } }","A.java")
    assert r[2][0]["confidence"]=="low"
    assert r[2][0]["category"]=="api_reference"

def manifest(tmp_path,xml="",yml=""):
    p=tmp_path/"AndroidManifest.xml"
    p.write_text('<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="demo.app">'+xml+'</manifest>')
    if yml:(tmp_path/"apktool.yml").write_text(yml)
    return parse_manifest(p)

def test_apktool_metadata(tmp_path):
    r=manifest(tmp_path,'<application/>',"""sdkInfo:
  minSdkVersion: 15
  targetSdkVersion: 22
versionInfo:
  versionCode: 1
  versionName: 1.0
""")
    assert r["sdk"]==dict(minSdkVersion=15,targetSdkVersion=22)
    assert r["application"]["version_name"]=="1.0"
    assert r["application"]["version_code"]==1
    assert r["manifest"]["interpretations"]["usesCleartextTraffic"]["value"] is True
    assert r["manifest"]["metadata_provenance"]["versionCode"]["sources"]==["apktool/apktool.yml"]

def test_conflicts(tmp_path):
    r=manifest(tmp_path,'<uses-sdk android:targetSdkVersion="28"/>',"""sdkInfo:
  targetSdkVersion: 22
""")
    assert r["sdk"]["targetSdkVersion"] is None
    assert r["manifest"]["metadata_warnings"]

def test_namespace_permissions(tmp_path):
    r=manifest(tmp_path,'<android:uses-permission android:name="requested"/><permission android:name="defined"/><uses-permission evil="x"/>')
    assert [p["name"] for p in r["permissions"]]==["requested","defined",None]
    assert [p["category"] for p in r["permissions"]]==["requested","declared","requested"]

def test_malformed_yaml(tmp_path):
    r=manifest(tmp_path,'<application/>',"sdkInfo: [")
    assert r["manifest"]["metadata_warnings"]

@pytest.mark.parametrize("target,expected",[(27,True),(28,False),(35,False)])
def test_cleartext_defaults(tmp_path,target,expected):
    r=manifest(tmp_path,f'<uses-sdk android:targetSdkVersion="{target}"/><application/>')
    assert r["manifest"]["interpretations"]["usesCleartextTraffic"]["value"]==expected

def test_network_override(tmp_path):
    r=manifest(tmp_path,'<application android:usesCleartextTraffic="true" android:networkSecurityConfig="@xml/network"/>')
    assert r["manifest"]["interpretations"]["usesCleartextTraffic"]["value"] is None

def test_classification():
    r=dict(application=dict(package_name="demo.app"),classes=[dict(name=n) for n in ("demo.app.A","com.google.gson.Gson","custom.other.B")],methods=[],security_indicators=[])
    classify(r)
    assert [c["origin"] for c in r["classes"]]==["application","dependency","unknown"]

@pytest.fixture
def report(tmp_path):
    work=tmp_path
    (work/"apktool").mkdir()
    (work/"jadx").mkdir()
    (work/"jadx/A.java").write_text('package demo.app; class A { void f(){} }')
    (work/"apktool/A.smali").write_text("fixture")
    (work/"apktool/AndroidManifest.xml").write_text('<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="demo.app" android:versionCode="1" android:versionName="1.0"><uses-sdk android:minSdkVersion="15" android:targetSdkVersion="22"/><application android:allowBackup="false" android:usesCleartextTraffic="false"/></manifest>')
    tools={n:dict(status="ok",version="1.0",exit_code=0) for n in ("jadx","apktool")}
    return extract(work,"a"*64,tools,Config())

def test_completed_report(report):
    assert report["analysis_status"]=="completed"
    validate_report(report)

@pytest.mark.parametrize("mutation",[
 lambda r:r["artifact_hashes"].update(apk_sha256="invalid"),
 lambda r:r["application"].update(version_name=None),
 lambda r:r["sdk"].update(targetSdkVersion=None),
 lambda r:r["methods"][0].update(class_id="broken"),
 lambda r:r["methods"][0].update(owner="wrong"),
 lambda r:r["classes"].append(copy.deepcopy(r["classes"][0])),
 lambda r:r["parsing_statistics"].update(total=50),
 lambda r:r["artifacts"].update(java=0),
 lambda r:r["toolchain"]["jadx"].update(status="failed"),
 lambda r:r["code_classification"]["counts"].update(application=999),
 lambda r:r["warnings"].append("incomplete"),
])
def test_invalid_reports(report,mutation):
    mutation(report)
    with pytest.raises(Exception):validate_report(report)

def test_evidence_references(report):
    report["security_indicators"]=[dict(id="x",type="test",description="x",severity="Info",confidence="low",
        evidence_refs=["missing"],analysis_status="static_indicator",standards=[],remediation="review",category="api_reference",owner=None)]
    with pytest.raises(ValueError,match="evidence"):validate_report(report)

def test_partial_decompilation_and_oversized(tmp_path,report):
    tools=report["toolchain"]
    tools["jadx"].update(status="failed",exit_code=1)
    r=extract(tmp_path,"a"*64,tools,replace(Config(),source_bytes=1))
    assert r["analysis_status"]=="partial" and r["parsing_statistics"]["skipped"]==1

def test_extraction_reproducible(tmp_path,report):
    again=extract(tmp_path,"a"*64,report["toolchain"],Config())
    assert report==again

def test_anonymous_ownership():
    s="package p; class A { void f(){ Object x=new Runnable(){ public void run(){} }; } }"
    for parser in (None,"tree-sitter"):
        c,m,*_=parse_source(s,"A.java",parser)
        assert len(c)==2
        assert m[1]["owner"]=="p.A.$anonymous1"
        assert m[1]["class_id"]==c[1]["id"]

def test_version_lexeme_and_duplicate_keys(tmp_path):
    r=manifest(tmp_path,"<application/>","versionInfo: {versionName: 1.00, versionCode: 1}")
    assert r["application"]["version_name"]=="1.00"
    r=manifest(tmp_path,"<application/>","sdkInfo: {targetSdkVersion: 22, targetSdkVersion: 28}")
    assert r["manifest"]["metadata_warnings"]

def test_symbolic_token_key_is_not_credential():
    s='class Protocol { String DATA_CALLBACK_TOKEN="data_callback_token"; }'
    assert not parse_source(s,"Protocol.java")[2]

def test_invalid_sdk_range(tmp_path):
    r=manifest(tmp_path,'<uses-sdk android:minSdkVersion="30" android:targetSdkVersion="22"/>')
    assert r["sdk"]["targetSdkVersion"] is None
    assert r["manifest"]["metadata_warnings"]
def test_source_statistics_consistency(report):
    report["source_files"][0]["status"]="skipped"
    with pytest.raises(ValueError):validate_report(report)
def test_unconditional_tls_return():
    s="class A implements HostnameVerifier { boolean verify(String h, SSLSession s) { if(h==null) return false; return true; } }"
    for parser in (None,"tree-sitter"):
        result=parse_source(s,"A.java",parser)
        assert result[2][0]["category"]=="api_reference"
def test_decompiler_stub():
    s='class A { void f() {throw new UnsupportedOperationException("Method not decompiled: synthetic");} }'
    for parser in (None,"tree-sitter"):
        assert parse_source(s,"A.java",parser)[1][0]["body_reconstruction"]=="stub"

def test_windows_long_source_path(tmp_path,report):
    from backend.static_engine.config import native_path
    java=native_path(tmp_path/"jadx"/("Deep"+("a"*175)+".java"))
    java.write_text("package demo.app; class Deep {}")
    result=extract(tmp_path,"a"*64,report["toolchain"],Config())
    assert result["parsing_statistics"]["total"]==2
    assert result["parsing_statistics"]["failed"]==0

def test_recovered_interface_has_no_unnameable_fields():
    s="interface A { public static final boolean FLAG; static { FLAG=true; } }"
    classes,methods,_,_,parser,complete=parse_source(s,"A.java")
    assert parser=="tree-sitter" and not complete
    assert all(f["name"] for c in classes for f in c["field_declarations"])

def test_orphan_recovery_does_not_invent_owner():
    classes,methods,_,_,parser,complete=parse_source("void orphan() {}", "Broken.java","tree-sitter")
    assert not complete
    assert not methods
