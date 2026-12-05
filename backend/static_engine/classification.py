"""Namespace classification, conservative known dependency prefixes."""
KNOWN = {"android.support.":"Android Support Library","androidx.":"AndroidX",
         "com.google.gson.":"Gson","com.google.android.gms.":"Google Play services",
         "okhttp3.":"OkHttp","okio.":"Okio","org.apache.http.":"Apache HTTP",
         "org.bouncycastle.":"Bouncy Castle","kotlin.":"Kotlin standard library"}
def classify(report):
    package=report["application"].get("package_name","")
    counts={"application":0,"dependency":0,"unknown":0}
    owners={}
    for c in report["classes"]:
        name=c["name"]
        label,reason="unknown","No recognized namespace evidence"
        if package and (name==package or name.startswith(package+".")):
            label,reason="application","Matches declared package namespace"
        else:
            match=next(((p,v) for p,v in KNOWN.items() if name.startswith(p)),None)
            if match: label,reason="dependency","Recognized prefix "+match[0]+" ("+match[1]+")"
        c["origin"]=label
        c["origin_reason"]=reason
        owners[name]=label
        counts[label]+=1
    for m in report["methods"]:
        m["origin"]=owners.get(m["owner"],"unknown")
    for indicator in report["security_indicators"]:
        indicator["origin"]=owners.get(indicator.get("owner"),"unknown")
    report["code_classification"]=dict(counts=counts,
        rule="Namespace attribution is heuristic. Repackaged or obfuscated code can remain unknown.")
