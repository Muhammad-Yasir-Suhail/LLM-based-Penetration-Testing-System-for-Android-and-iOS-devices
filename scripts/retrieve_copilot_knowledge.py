import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "main-engine"))
from member2.rag.store import Document, OWASP_PATH, RagStore


GUIDANCE = {
    "tls_validation": ("MASVS-NETWORK-1", "trustmanager hostnameverifier", "TLS certificate validation",
        "Protect traffic with TLS and verify the certificate chain and server identity.",
        "Use platform TLS validation and remove permissive trust managers and hostname verifiers."),
    "secret_literal": ("MASVS-STORAGE-1", "hardcoded_secret credentials", "Credential handling",
        "Sensitive data needs protection throughout its lifecycle, including in the app package.",
        "Remove embedded credentials and rotate any confirmed exposed credentials."),
    "storage_reference": ("MASVS-STORAGE-1", "insecure_storage sharedpreferences sqlite", "Sensitive data storage",
        "A storage API reference alone does not show that sensitive data is stored without protection.",
        "Identify what is stored, minimize retention, and use platform backed protection for sensitive data."),
    "webview_interface": ("MASVS-PLATFORM-2", "webview javascriptinterface", "WebView bridges",
        "WebView bridges expose native methods to content loaded in the view.",
        "Avoid exposing native methods to untrusted content; remove unnecessary bridges."),
    "webview_configuration": ("MASVS-PLATFORM-2", "webview platform", "WebView settings",
        "The risk of a WebView setting depends on what content the view can load.",
        "Restrict content to trusted origins and enable JavaScript only where needed."),
    "usesCleartextTraffic": ("MASVS-NETWORK-1", "network", "Cleartext traffic",
        "Allowing cleartext traffic does not prove an HTTP request was sent.",
        "Use HTTPS and disable cleartext access in release network security configuration where possible."),
}


def retrieve(keys):
    with open(OWASP_PATH, encoding="utf-8") as source:
        vectors = json.load(source)["vectors"]
    supported = {entry[0] for entry in GUIDANCE.values()}
    documents = [
        Document(vector["id"], "owasp_vector", vector["title"], vector["tags"],
                 vector["id"], " ".join(vector["tags"]))
        for vector in vectors if vector["id"] in supported
    ]
    store = RagStore(documents)
    result = {}
    for key in dict.fromkeys(keys):
        if key not in GUIDANCE:
            continue
        control, query, title, summary, remediation = GUIDANCE[key]
        if any(doc.id == control for doc, _ in store.retrieve(query, k=len(documents))):
            result[key] = dict(control=control, title=title, summary=summary, remediation=remediation)
    return result


if __name__ == "__main__":
    print(json.dumps(retrieve(sys.argv[1:9]), ensure_ascii=True))
