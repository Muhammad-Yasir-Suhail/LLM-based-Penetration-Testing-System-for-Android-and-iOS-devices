"""Bounded sequential decoding, reusable source extraction and validated export."""
import json
import os
import shutil
import time
import uuid
from pathlib import Path
from .config import Config,native_path
from .apk_validator import validate
from .toolchain import commands,execute,health,footprint
from .manifest_parser import parse_manifest
from .ast_parser import parse_source
from .schema_exporter import save
from .classification import classify
from .detectors import manifest_indicators

def progress(work,stage):
    temporary=work/"progress.tmp"
    temporary.write_text(json.dumps(dict(stage=stage,pid=os.getpid())),encoding="utf-8")
    temporary.replace(work/"progress.json")

def extract(work,digest,tools,cfg):
    report=dict(schema_version="1.1.0",analysis_status="partial",
        application=dict(package_name="",version_name=None,version_code=None),
        sdk=dict(minSdkVersion=None,targetSdkVersion=None),artifact_hashes=dict(apk_sha256=digest),
        toolchain=tools,manifest={},permissions=[],components=[],intent_filters=[],deep_links=[],
        classes=[],methods=[],security_indicators=[],evidence=[],source_files=[],
        parsing_statistics=dict(total=0,primary=0,fallback=0,failed=0,skipped=0,incomplete=0),
        warnings=[],limitations=["Static evidence does not establish runtime exploitability.",
        "Lexical type attribution does not resolve a complete call graph.",
        "Reflection, native code, resource secrets, obfuscation and reconstructed source errors limit detection.",
        "Namespace attribution is heuristic. Unknown code is preserved."])
    for name,tool in tools.items():
        if tool["status"]!="ok": report["warnings"].append(name+" "+tool["status"])
    progress(work,"manifest")
    try:
        report.update(parse_manifest(work/"apktool/AndroidManifest.xml"))
        report["warnings"].extend(report["manifest"]["metadata_warnings"])
    except Exception:
        report["warnings"].append("Decoded Manifest unavailable or invalid")
    if (not report["application"]["package_name"] or report["application"]["version_code"] is None or
        report["application"]["version_name"] is None or any(v is None for v in report["sdk"].values())):
        report["warnings"].append("Application identity, version or SDK metadata incomplete")
    progress(work,"ast")
    package_path="/"+report["application"]["package_name"].replace(".","/")+"/"
    java_root=native_path(work/"jadx")
    def source_name(file):
        return "jadx/"+file.relative_to(java_root).as_posix()
    sources=sorted(java_root.rglob("*.java"),key=lambda f:(
        package_path not in source_name(f),source_name(f)))
    stats=report["parsing_statistics"]
    stats["total"]=len(sources)
    for index,file in enumerate(sources):
        name=source_name(file)
        entry=dict(source=name,parser="none",status="skipped",reason=None)
        if index>=cfg.sources or file.stat().st_size>cfg.source_bytes:
            stats["skipped"]+=1
            entry["reason"]="source count limit" if index>=cfg.sources else "source byte limit"
        else:
            try:
                c,m,i,e,parser,complete=parse_source(file.read_text(encoding="utf-8",errors="strict"),name)
                report["classes"].extend(c)
                report["methods"].extend(m)
                report["security_indicators"].extend(i)
                report["evidence"].extend(e)
                stats["primary" if parser=="javalang" else "fallback"]+=1
                if not complete:stats["incomplete"]+=1
                entry.update(parser=parser,status="complete" if complete else "incomplete",
                             reason=None if complete else "syntax errors recovered by Tree-sitter")
            except Exception as error:
                stats["failed"]+=1
                entry.update(status="failed",reason=type(error).__name__)
        report["source_files"].append(entry)
    report["artifacts"]={kind:sum(1 for _ in native_path(work/folder).rglob(pattern)) for kind,folder,pattern in
        [("java","jadx","*.java"),("smali","apktool","*.smali"),("xml","apktool","*.xml")]}
    if not report["classes"]:report["warnings"].append("No class declarations extracted")
    if not all(report["artifacts"].values()):report["warnings"].append("Required decoder artifacts missing")
    if any(stats[k] for k in ("failed","skipped","incomplete")):report["warnings"].append("Source coverage incomplete")
    report["decompilation_statistics"]=dict(stub_methods=sum(m.get("body_reconstruction")=="stub" for m in report["methods"]))
    if report["decompilation_statistics"]["stub_methods"]:report["warnings"].append("Reconstructed method stubs require manual review")
    indicators,evidence=manifest_indicators(report)
    report["security_indicators"].extend(indicators)
    report["evidence"].extend(evidence)
    classify(report)
    report["warnings"]=list(dict.fromkeys(report["warnings"]))
    if not report["warnings"]:report["analysis_status"]="completed"
    progress(work,"export")
    save(report,work/"app_schema.json")
    progress(work,report["analysis_status"])
    return report

def analyze(apk,cfg=None,work=None):
    cfg=cfg or Config()
    work=work or cfg.jobs/uuid.uuid4().hex
    work.mkdir(parents=True,exist_ok=True)
    start=time.monotonic()
    try:
        progress(work,"validation")
        target=work/"input.apk"
        if Path(apk).stat().st_size>cfg.apk_bytes:raise ValueError("APK size exceeded")
        shutil.copyfile(apk,target)
        digest,dex=validate(target,cfg)
        telemetry=dict(versions=health(cfg,work),dex_files=dex)
        tools={}
        (work/"telemetry.json").write_text(json.dumps(telemetry,indent=2),encoding="utf-8")
        cmds=commands(cfg)
        for name in ("jadx","apktool"):
            progress(work,name)
            args=["-j","2","--no-res","-d",str(work/"jadx"),str(target)] if name=="jadx" else [
                # Apktool 2.9.x has no -j option; passing it makes every decode fail.
                "d","-f","-p",str(work/"framework"),"-o",str(work/"apktool"),str(target)]
            telemetry[name]=execute(cmds[name]+args if cmds[name] else None,work,cfg)
            (work/"telemetry.json").write_text(json.dumps(telemetry,indent=2),encoding="utf-8")
            tools[name]=dict(status=telemetry[name]["status"],version=telemetry["versions"][name]["version"],
                             exit_code=telemetry[name]["exit_code"])
        footprint(work,cfg.output+cfg.apk_bytes,cfg.entries*3)
        extract(work,digest,tools,cfg)
        telemetry["total_seconds"]=round(time.monotonic()-start,3)
        (work/"telemetry.json").write_text(json.dumps(telemetry,indent=2),encoding="utf-8")
        return work
    except BaseException:
        progress(work,"failed")
        raise
