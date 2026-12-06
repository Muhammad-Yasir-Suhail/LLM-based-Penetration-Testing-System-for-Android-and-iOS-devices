"""Small provisional module validation. No whole-application accuracy claim."""
import argparse
import hashlib
import json
from pathlib import Path
from backend.static_engine.ast_parser import parse_source
from backend.static_engine.schema_exporter import validate_report
p=argparse.ArgumentParser()
p.add_argument("job")
a=p.parse_args()
work=Path(a.job)
root=Path(__file__).resolve().parents[1]
reference=root/"backend/evaluation"
def metrics(tp,fp,fn,tn):
    precision=tp/(tp+fp) if tp+fp else None
    recall=tp/(tp+fn) if tp+fn else None
    return dict(tp=tp,fp=fp,fn=fn,tn=tn,precision=precision,recall=recall,
        f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
        jaccard=tp/(tp+fp+fn) if tp+fp+fn else None)
controlled=json.loads((reference/"controlled_reference.json").read_text())
categories={"tls_validation","secret_literal","webview_interface","webview_configuration","storage_reference"}
scores={}
for parser in (None,"tree-sitter"):
    tp=fp=fn=tn=0
    for case in controlled["cases"]:
        predicted={i["type"] for i in parse_source(case["source"],case["id"]+".java",parser)[2]}
        expected=set(case["expected"])
        tp+=len(predicted&expected);fp+=len(predicted-expected);fn+=len(expected-predicted);tn+=len(categories-predicted-expected)
    scores[parser or "javalang"]=metrics(tp,fp,fn,tn)
actual=json.loads((work/"app_schema.json").read_text())
validate_report(actual)
ref=json.loads((reference/"artifact_reference.json").read_text())
tp=fp=fn=tn=0
cache={}
for case in ref["cases"]:
    file=work/ref["relative_source_root"]/case["file"]
    if hashlib.sha256(file.read_bytes()).hexdigest()!=case["sha256"]:raise ValueError("Reference source differs")
    if case["file"] not in cache:
        evidence={e["id"]:e for e in actual["evidence"]}
        relative=file.relative_to(work).as_posix()
        cache[case["file"]]={i["type"] for i in actual["security_indicators"]
            if any(evidence[e]["source"]==relative for e in i["evidence_refs"])}
    prediction=case["category"] in cache[case["file"]]
    expected=case["expected"]
    tp+=int(prediction and expected);fp+=int(prediction and not expected)
    fn+=int(not prediction and expected);tn+=int(not prediction and not expected)
metadata={**actual["application"],**actual["sdk"]}
extraction=ref["extraction"]
found_classes={c["name"] for c in actual["classes"]}
found_methods={m["signature"] for m in actual["methods"]}
expected_components=ref["components"]
actual_components={c["name"]:c["effective_exported"] for c in actual["components"]}
component_tp=len(set(expected_components)&set(actual_components))
permission_actual={p["name"] for p in actual["permissions"] if p["category"]=="requested"}
permission_expected=set(ref["requested_permissions"])
summary=dict(component_extraction=metrics(component_tp,len(set(actual_components)-set(expected_components)),len(set(expected_components)-set(actual_components)),0),
    export_semantics=dict(correct=sum(actual_components.get(k)==v for k,v in expected_components.items()),total=len(expected_components)),
    permission_extraction=metrics(len(permission_actual&permission_expected),len(permission_actual-permission_expected),len(permission_expected-permission_actual),0),
    review_status=ref["review_status"],scope="Limited preselected indicator predicates and declaration metadata",
    controlled=scores,artifact_predicates=metrics(tp,fp,fn,tn),
    metadata=dict(correct=sum(metadata.get(k)==v for k,v in ref["metadata"].items()),total=len(ref["metadata"])),
    extraction=dict(classes_found=len(set(extraction["classes"])&found_classes),classes_expected=len(extraction["classes"]),
        signatures_found=len(set(extraction["methods"])&found_methods),signatures_expected=len(extraction["methods"])),
    coverage=actual["parsing_statistics"],decoder_telemetry=json.loads((work/"telemetry.json").read_text()))
out=root/"docs/member01/evaluation_results.json"
out.write_text(json.dumps(summary,indent=2))
print(json.dumps({k:v for k,v in summary.items() if k!="decoder_telemetry"},indent=2))
