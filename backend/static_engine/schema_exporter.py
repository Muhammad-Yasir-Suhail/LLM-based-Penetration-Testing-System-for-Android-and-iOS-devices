"""Structural JSON Schema and cross-reference/completion consistency checks."""
import json
import re
from pathlib import Path
from jsonschema import Draft202012Validator

def obj(properties,required=None):
    return dict(type="object",properties=properties,required=required or list(properties))
STRING={"type":"string"}
TEXT={"type":"string","minLength":1}
NULLTEXT={"type":["string","null"]}
INTEGER={"type":"integer","minimum":0}
NULLINT={"type":["integer","null"],"minimum":0}
def array(items):return dict(type="array",items=items)
SOURCE=obj(dict(id=TEXT,name=TEXT,source=TEXT,line={"type":["integer","null"],"minimum":1},
                provenance={"enum":["javalang","tree-sitter"]},extraction_complete={"type":"boolean"},origin={"enum":["application","dependency","unknown"]}))
CLASS={**SOURCE,"properties":{**SOURCE["properties"],"parents":array(TEXT),"superclasses":array(TEXT),"interfaces":array(TEXT),
    "fields":array(TEXT),"field_declarations":array(obj(dict(name=TEXT,type=NULLTEXT,line=NULLINT))),"imports":array(TEXT),"annotations":array(TEXT),"package":STRING},
    "required":SOURCE["required"]+["parents","superclasses","interfaces","fields","field_declarations","imports","annotations","package"]}
METHOD={**SOURCE,"properties":{**SOURCE["properties"],"owner":TEXT,"class_id":TEXT,"signature":TEXT,"parameters":array(NULLTEXT),
    "return_type":NULLTEXT,"annotations":array(TEXT),"invocations":array({"type":"object"})},
    "required":SOURCE["required"]+["owner","class_id","signature","parameters","return_type","annotations","invocations"]}
SECTIONS=dict(schema_version={"const":"1.1.0"},analysis_status={"enum":["completed","partial","failed"]},
    application=obj(dict(package_name=STRING,version_name=NULLTEXT,version_code=NULLINT)),
    sdk=obj(dict(minSdkVersion=NULLINT,targetSdkVersion=NULLINT)),
    artifact_hashes=obj(dict(apk_sha256={"type":"string","pattern":"^[a-f0-9]{64}$"})),
    toolchain=obj({name:obj(dict(status={"enum":["ok","failed","timeout","output_limit","launch_error","unavailable"]},
                    version=NULLTEXT,exit_code={"type":["integer","null"]})) for name in ("jadx","apktool")}),
    manifest={"type":"object"},permissions=array(obj(dict(kind=TEXT,category={"enum":["requested","declared"]},
                    name=NULLTEXT,runtime_grant={"const":"unknown"},raw={"type":"object"},evidence=TEXT))),
    components=array(obj(dict(id=TEXT,type={"enum":["activity","activity-alias","service","receiver","provider"]},
                    name=TEXT,effective_exported={"type":["boolean","null"]},reasoning_rule=TEXT,raw={"type":"object"},evidence=TEXT),
                    ["id","type","name","effective_exported","reasoning_rule","raw","evidence"])),
    intent_filters=array(obj(dict(component=TEXT,actions=array(NULLTEXT),categories=array(NULLTEXT),data=array({"type":"object"})))),
    deep_links=array(obj(dict(component=TEXT,schemes=array(TEXT),data=array({"type":"object"})),["component","schemes","data"])),
    classes=array(CLASS),methods=array(METHOD),
    security_indicators=array(obj(dict(id=TEXT,type=TEXT,description=TEXT,severity={"enum":["Info","Low","Medium","High"]},
        confidence={"enum":["low","medium","high"]},evidence_refs={"type":"array","minItems":1,"items":TEXT},
        analysis_status={"const":"static_indicator"},standards=array(TEXT),remediation=TEXT,category=TEXT,owner=NULLTEXT))),
    evidence=array(obj(dict(id=TEXT,source=TEXT,line=NULLINT,context=TEXT))),
    parsing_statistics=obj({k:INTEGER for k in ("total","primary","fallback","failed","skipped","incomplete")}),
    artifacts=obj({k:INTEGER for k in ("java","smali","xml")}),warnings=array(TEXT),limitations=array(TEXT),
    code_classification=obj(dict(counts=obj({k:INTEGER for k in ("application","dependency","unknown")}),rule=TEXT)),
    source_files=array(obj(dict(source=TEXT,parser={"enum":["javalang","tree-sitter","none"]},
                               status={"enum":["complete","incomplete","failed","skipped"]},reason=NULLTEXT))))
SCHEMA={"$schema":"https://json-schema.org/draft/2020-12/schema","$id":"https://vulnscope.local/app_schema/1.1.0",
        "type":"object","required":list(SECTIONS),"properties":SECTIONS}
def validate_report(report):
    Draft202012Validator(SCHEMA).validate(report)
    ids=set()
    for section in ("classes","methods","security_indicators","evidence","components"):
        for entry in report[section]:
            if entry["id"] in ids:raise ValueError("Duplicate identifier")
            ids.add(entry["id"])
    classes={c["id"]:c for c in report["classes"]}
    for method in report["methods"]:
        owner=classes.get(method["class_id"])
        if not owner or owner["name"]!=method["owner"] or owner["source"]!=method["source"]:
            raise ValueError("Broken method ownership")
    evidence={e["id"] for e in report["evidence"]}
    names={c["name"] for c in report["classes"]}
    for indicator in report["security_indicators"]:
        if not set(indicator["evidence_refs"])<=evidence:raise ValueError("Broken evidence reference")
        if indicator["owner"] and indicator["owner"] not in names:raise ValueError("Broken indicator owner")
    components={c["name"] for c in report["components"]}
    if any(e["component"] not in components for key in ("intent_filters","deep_links") for e in report[key]):
        raise ValueError("Broken component reference")
    sdk=report["sdk"]
    if all(v is not None for v in sdk.values()) and sdk["targetSdkVersion"]<sdk["minSdkVersion"]:
        raise ValueError("Contradictory SDK range")
    stats=report["parsing_statistics"]
    if stats["total"]!=sum(stats[k] for k in ("primary","fallback","failed","skipped")):
        raise ValueError("Inconsistent parser partition")
    if stats["incomplete"]>stats["primary"]+stats["fallback"] or report["artifacts"]["java"]!=stats["total"]:
        raise ValueError("Inconsistent parser coverage")
    files=report["source_files"]
    if len(files)!=stats["total"] or len({f["source"] for f in files})!=len(files):
        raise ValueError("Inconsistent source inventory")
    observed=dict(primary=sum(f["parser"]=="javalang" for f in files),
                  fallback=sum(f["parser"]=="tree-sitter" for f in files),
                  failed=sum(f["status"]=="failed" for f in files),
                  skipped=sum(f["status"]=="skipped" for f in files),
                  incomplete=sum(f["status"]=="incomplete" for f in files))
    if any(stats[k]!=v for k,v in observed.items()):raise ValueError("Source statuses disagree with statistics")
    sources={f["source"] for f in files if f["status"] in {"complete","incomplete"}}
    if any(c["source"] not in sources for c in report["classes"]):raise ValueError("Declaration outside parsed sources")
    if any(m["origin"]!=classes[m["class_id"]]["origin"] for m in report["methods"]):
        raise ValueError("Method classification disagrees with class")
    for k in ("application","dependency","unknown"):
        if report["code_classification"]["counts"][k]!=sum(c["origin"]==k for c in report["classes"]):
            raise ValueError("Inconsistent code classification")
    for tool in report["toolchain"].values():
        if (tool["status"]=="ok" and tool["exit_code"]!=0) or (tool["status"]=="failed" and tool["exit_code"] in (0,None)):
            raise ValueError("Contradictory tool status")
    if report["analysis_status"]=="completed" and (
        any(not f["type"] for c in report["classes"] for f in c["field_declarations"]) or
        any(any(t is None for t in m["parameters"]) for m in report["methods"])):
        raise ValueError("Completed report has unresolved declaration types")
    if report["analysis_status"]=="completed" and any(m.get("body_reconstruction")=="stub" for m in report["methods"]):
        raise ValueError("Completed report contains decompiler stubs")
    if report["analysis_status"]=="completed":
        app=report["application"]
        if (not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+",app["package_name"]) or
            app["version_code"] is None or not app["version_name"] or
            any(v is None for v in report["sdk"].values()) or
            report["warnings"] or any(stats[k] for k in ("failed","skipped","incomplete")) or
            any(t["status"]!="ok" for t in report["toolchain"].values()) or
            not report["classes"] or not all(report["artifacts"].values())):
            raise ValueError("Falsely completed analysis")
    return report

def save(report,path):
    validate_report(report)
    path=Path(path)
    temporary=path.with_suffix(path.suffix+".tmp")
    temporary.write_text(json.dumps(report,sort_keys=True,indent=2),encoding="utf-8")
    temporary.replace(path)
