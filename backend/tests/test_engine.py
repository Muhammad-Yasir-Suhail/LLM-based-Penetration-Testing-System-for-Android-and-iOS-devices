import json
import zipfile
from pathlib import Path
from dataclasses import replace
import pytest
from backend.static_engine.ast_parser import parse_source
from backend.static_engine.manifest_parser import parse_manifest
from backend.static_engine.apk_validator import validate
from backend.static_engine.config import Config
from backend.static_engine.schema_exporter import save
from backend.static_engine.toolchain import execute
def test_primary():
    c,m,i,e,p,ok=parse_source('package demo; class A { class B {} @JavascriptInterface public void f(int x) {} String apiKey="synthetic_value"; }',"A.java")
    assert p=="javalang" and ok and len(c)==2 and m[0]["parameters"]==["int"]
    assert {x["type"] for x in i}=={"secret_literal","webview_interface"}
    assert "synthetic_value" not in json.dumps([c,m,i,e])
def test_fallback():
    c,m,i,e,p,ok=parse_source('record A(String name) { @JavascriptInterface public void run() {} }',"A.java")
    assert p=="tree-sitter" and ok and c and m and i
def test_benign():
    assert parse_source('class A { String label="hello world"; void f() {} }',"A.java")[2]==[]
def test_malformed():
    assert not parse_source('class A { void f( {',"A.java")[-1]
@pytest.mark.parametrize("sdk,tag,expected",[(30,"activity",True),(31,"activity",None),(17,"provider",False),(16,"provider",None)])
def test_manifest(tmp_path,sdk,tag,expected):
    f=tmp_path/"m.xml"
    f.write_text(f'<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="demo"><uses-sdk android:targetSdkVersion="{sdk}"/><uses-permission android:name="x"/><application><{tag} android:name=".A"><intent-filter><action android:name="a"/><data android:scheme="demo" android:host="example"/></intent-filter></{tag}></application></manifest>')
    r=parse_manifest(f)
    assert r["components"][0]["effective_exported"] is expected
    assert r["components"][0]["name"]=="demo.A" and r["deep_links"][0]["host"]=="example"
    assert r["permissions"][0]["runtime_grant"]=="unknown"
def test_secure_xml(tmp_path):
    f=tmp_path/"m.xml"; f.write_text('<!DOCTYPE x [<!ENTITY a "secret">]><manifest>&a;</manifest>')
    with pytest.raises(Exception): parse_manifest(f)
@pytest.mark.parametrize("name",["../evil","/absolute","A/../b","CON","a\\b"])
def test_archive_path(tmp_path,name):
    f=tmp_path/"a.apk"
    with zipfile.ZipFile(f,"w") as z: z.writestr(name,"x")
    with pytest.raises(ValueError): validate(f,Config())
def test_missing_manifest(tmp_path):
    f=tmp_path/"a.apk"
    with zipfile.ZipFile(f,"w") as z: z.writestr("thing","x")
    with pytest.raises(ValueError): validate(f,Config())
def test_corrupt(tmp_path):
    f=tmp_path/"a.apk";f.write_bytes(b"corrupt")
    with pytest.raises(ValueError): validate(f,Config())
def test_deterministic():
    s='class A { void run() {} }'
    assert parse_source(s,"A.java")==parse_source(s,"A.java")
def test_missing_tool(tmp_path):
    assert execute(None,tmp_path,Config())["status"]=="unavailable"
def test_timeout(tmp_path):
    import sys
    r=execute([sys.executable,"-c","import time;time.sleep(5)"],tmp_path,replace(Config(),timeout=1))
    assert r["status"]=="timeout"
def test_schema_rejects_missing(tmp_path):
    with pytest.raises(Exception): save({},tmp_path/"schema.json")

@pytest.mark.parametrize("source,kind",[
('class A implements X509TrustManager { public void checkServerTrusted(X509Certificate[] c,String a) {} }',"tls_validation"),
('class A { Context ctx; void f(){ ctx.getSharedPreferences("settings",0); } }',"storage_reference"),
('class A { WebView view; void f(){ view.setJavaScriptEnabled(true); } }',"webview_configuration")])
def test_rules(source,kind):
    assert kind in {i["type"] for i in parse_source(source,"A.java")[2]}
def test_size_limit(tmp_path):
    f=tmp_path/"a.apk";f.write_bytes(b"123")
    with pytest.raises(ValueError): validate(f,replace(Config(),apk_bytes=2))

def test_subprocess_registry_cleared(tmp_path):
    import sys
    from backend.static_engine.toolchain import _active
    execute([sys.executable,"-c","pass"],tmp_path,Config())
    assert not _active
