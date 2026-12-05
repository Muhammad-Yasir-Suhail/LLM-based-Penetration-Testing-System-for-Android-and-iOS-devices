"""Evidence-backed lexical AST indicators. Rules never claim runtime verification."""
import re
import json
from .ast_parser import stable
RULES = {
 "tls_validation":("Review certificate and hostname validation, including all branches and delegated calls.",["MASVS-NETWORK-1","CWE-295"]),
 "secret_literal":("Remove embedded credentials and rotate confirmed secrets through an authorized process.",["MASVS-STORAGE-1","CWE-798"]),
 "webview_interface":("Expose only essential annotated methods to trusted WebView content.",["MASVS-PLATFORM-2"]),
 "webview_configuration":("Review JavaScript and bridge settings together with content origin controls.",["MASVS-PLATFORM-2"]),
 "storage_reference":("Review the sensitivity, encryption and access mode of data written through this API.",["MASVS-STORAGE-1"]),
 "manifest_configuration":("Review the recorded application configuration against release requirements.",["MASVS-PLATFORM-1"])
}
def detect(classes,methods,literals,file,complete):
    indicators,evidence={},{}
    by_name={c["name"]:c for c in classes}
    def emit(kind,line,context,owner,confidence="medium",category="api_reference",detail=None):
        eid=stable(file,line,kind,owner,context,json.dumps(detail or {},sort_keys=True))
        evidence[eid]=dict(id=eid,source=file,line=line,context=context,owner=owner,
            extraction_complete=complete,detail=detail or {})
        remediation,standards=RULES[kind]
        indicators[eid]=dict(id=stable(eid,"indicator"),type=kind,description=context,
            severity="Low" if category=="suspicious_configuration" else "Info",
            confidence=confidence,evidence_refs=[eid],analysis_status="static_indicator",
            category=category,owner=owner,standards=standards,remediation=remediation)
    def types_for(c,m):
        return {**{f["name"]:f["type"] for f in c["field_declarations"]},
                **{p["name"]:p["type"] for p in m["parameter_declarations"]},**m["local_types"]}
    for m in methods:
        c=by_name.get(m["owner"])
        if not c:continue
        bases=[b.split("<")[0].split(".")[-1] for b in c["parents"]]
        trusted=any(x in bases for x in ("X509TrustManager","X509ExtendedTrustManager","HostnameVerifier"))
        tls_signature=(m["name"] in {"checkServerTrusted","checkClientTrusted"} and
                       len(m["parameters"])>=2 and "X509Certificate" in (m["parameters"][0] or "") and "String" in (m["parameters"][1] or ""))
        hostname_signature=(m["name"]=="verify" and len(m["parameters"])==2 and
                            "String" in (m["parameters"][0] or "") and "SSLSession" in (m["parameters"][1] or ""))
        shadowed=any(other["name"].split(".")[-1] in bases for other in classes if other is not c)
        resolved=any(b.startswith("javax.net.ssl.") for b in c["parents"]) or any(i.startswith("javax.net.ssl.") for i in c["imports"])
        if trusted and not shadowed and (tls_signature or hostname_signature):
            calls=[call["name"] for call in m["invocations"]]
            suspicious=m["body_reconstruction"]=="available" and m["body_present"] and ((tls_signature and m["body_empty"]) or (hostname_signature and m["unconditional_true"] and not calls))
            emit("tls_validation",m["line"],
                "TLS interface implementation has an empty validation body or unconditional true indicator." if suspicious else
                "TLS interface implementation found. Delegation and validation semantics require review.",
                m["owner"],"high" if complete and suspicious and resolved else "medium",
                "suspicious_configuration" if suspicious else "api_reference",
                dict(signature=m["signature"],body_present=m["body_present"],body_empty=m["body_empty"],
                     validation_calls_present=any(x in {"checkServerTrusted","checkClientTrusted","checkValidity","verify"} for x in calls),
                     incomplete_source=not complete or m["body_reconstruction"]=="stub"))
        if any(a.split(".")[-1]=="JavascriptInterface" for a in m["annotations"]):
            emit("webview_interface",m["line"],"Method is exposed through a JavascriptInterface annotation.",
                 m["owner"],"high",detail=dict(signature=m["signature"]))
        environment=types_for(c,m)
        android_context=any(b in {"Activity","Context","Application","Service","ContextWrapper","SQLiteOpenHelper"} for b in bases)
        for call in m["invocations"]:
            qualifier=call["qualifier"].removeprefix("this.")
            receiver=environment.get(qualifier,"")
            name=call["name"]
            if name in {"setJavaScriptEnabled","addJavascriptInterface"}:
                known=any(t in (receiver or "") for t in ("WebView","WebSettings"))
                imported=any("android.webkit." in i for i in c["imports"])
                if known or imported:
                    enabled=name=="setJavaScriptEnabled" and call["boolean_arguments"]==["true"]
                    emit("webview_configuration",call["line"],name+" reference with "+("resolved WebView receiver." if known else "unresolved receiver and WebView imports."),
                         m["owner"],"high" if known else "low",
                         "suspicious_configuration" if enabled and known else "api_reference",detail=dict(boolean_arguments=call["boolean_arguments"]))
            if name in {"getSharedPreferences","openFileOutput","openOrCreateDatabase","getWritableDatabase","getReadableDatabase","getPreferences"}:
                known=android_context or any(t in (receiver or "") for t in ("Context","Activity","SQLite","File"))
                imported=any(i.startswith(("android.content.","android.database.","android.app.")) for i in c["imports"])
                if known or imported:
                    emit("storage_reference",call["line"],name+" storage API reference. Data sensitivity and protection are unresolved.",
                         m["owner"],"high" if known else "low")
    for owner,name,value,line in literals:
        if owner not in by_name:continue
        if re.sub(r"[^a-z0-9]","",value.lower()) != re.sub(r"[^a-z0-9]","",name.lower()) and not re.search(r"pattern|regex|label|hint|error|message",name,re.I) and re.search(r"secret|password|passwd|token|api.?key|credential",name,re.I) and len(value)>=6 and value.lower() not in {"password","secret","token","changeme","example","placeholder"}:
            emit("secret_literal",line,"Credential-like string initializer in "+name+" [REDACTED].",owner,
                 "medium","potential_security_issue",dict(variable=name,value="[REDACTED]"))
    return sorted(indicators.values(),key=lambda x:x["id"]),sorted(evidence.values(),key=lambda x:x["id"])

def manifest_indicators(report):
    indicators,evidence=[],[]
    for key in ("debuggable","allowBackup","usesCleartextTraffic"):
        entry=report["manifest"].get("interpretations",{}).get(key,{})
        if entry.get("value") is not True:continue
        eid=stable("manifest",key)
        evidence.append(dict(id=eid,source="apktool/AndroidManifest.xml",line=None,
            context=key+" is enabled by explicit configuration or SDK default.",owner=None,
            extraction_complete=True,detail=entry))
        indicators.append(dict(id=stable(eid,"indicator"),type="manifest_configuration",
            description=key+" enabled. Review deployment requirements and platform behavior.",
            severity="Info",confidence="high",category="configuration",owner=None,
            evidence_refs=[eid],analysis_status="static_indicator",standards=RULES["manifest_configuration"][1],
            remediation=RULES["manifest_configuration"][0]))
    return indicators,evidence
