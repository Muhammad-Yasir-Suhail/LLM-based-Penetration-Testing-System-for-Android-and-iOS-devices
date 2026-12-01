"""Real-world and negative (secure) training/eval examples.

Step 1 upgrade for Member 2. The synthetic generator in ``build_dataset`` teaches the
finding->hook->remediation->MASVS mapping at scale; this module grounds the model in
**real benchmark apps** and in **restraint**:

  * ``insecurebank_examples`` - authentic findings from **InsecureBankv2**
    (``com.android.insecurebankv2``). Used in the TRAIN split.
  * ``androgoat_examples``    - authentic findings from **AndroGoat**
    (``owasp.sat.agoat``). Used in the EVAL split, so evaluation is on a *real app the
    model never trained on* (true generalisation).
  * ``negative_examples``     - findings that are actually SECURE, where the right
    answer is "no exploit needed; already mitigated". These reduce false positives.

Class/method names are the real ones from the two benchmarks' ground-truth answer keys
(``eval/ground_truth/*.truth.json``), not invented.
"""

from __future__ import annotations

from typing import Any

from member2.dataset.build_dataset import _example, _secure_example
from member2.rag.store import RagStore

# -- shared, correct remediations per category (concise, reusable) -----------
REM = {
    "ssl_trustmanagers": (
        "<!-- res/xml/network_security_config.xml -->\n"
        "<network-security-config>\n  <base-config cleartextTrafficPermitted=\"false\">\n"
        "    <trust-anchors><certificates src=\"system\"/></trust-anchors>\n"
        "  </base-config>\n</network-security-config>\n"
        "// Delete the custom/empty X509TrustManager; use the platform default + pinning."
    ),
    "cleartext_endpoints": (
        "// Forbid cleartext and move the endpoint to HTTPS.\n"
        "<application android:usesCleartextTraffic=\"false\" ... />\n"
        "// Use an https:// base URL and enforce TLS 1.2+."
    ),
    "hardcoded_secrets": (
        "// Remove the constant from source and rotate the exposed value immediately.\n"
        "String token = secureApi.fetchEphemeralToken(userSession); // never a compiled constant\n"
        "// Keys that must ship belong in the NDK behind Play Integrity attestation."
    ),
    "crypto_misuse": (
        "// Replace weak crypto with AES-256-GCM and a Keystore key.\n"
        "KeyGenParameterSpec spec = new KeyGenParameterSpec.Builder(\"app_key\",\n"
        "  KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)\n"
        "  .setBlockModes(KeyProperties.BLOCK_MODE_GCM)\n"
        "  .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)\n"
        "  .setKeySize(256).build();\n// Fresh 12-byte random IV per message."
    ),
    "sensitive_storage": (
        "// Encrypt at rest with Jetpack Security.\n"
        "MasterKey key = new MasterKey.Builder(context)\n"
        "  .setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build();\n"
        "SharedPreferences prefs = EncryptedSharedPreferences.create(context, \"secure_prefs\", key,\n"
        "  PrefKeyEncryptionScheme.AES256_SIV, PrefValueEncryptionScheme.AES256_GCM);\n"
        "// For databases use SQLCipher; set android:allowBackup=\"false\"."
    ),
    "root_detection": (
        "// Root detection is defence-in-depth, not a boundary.\n"
        "// Attest with Play Integrity server-side; never gate server actions on a client root check;\n"
        "// encrypt local data with Keystore so a rooted device still cannot trivially read it."
    ),
    "javascript_interfaces": (
        "// Do not expose native objects to untrusted web content.\n"
        "webView.getSettings().setJavaScriptEnabled(false); // enable only if essential\n"
        "// If a bridge is required, load only app-bundled HTTPS content and annotate every\n"
        "// exposed method with @JavascriptInterface, validating all arguments."
    ),
    "content_provider": (
        "// Lock down the provider.\n"
        "<provider android:name=\".TrackUserContentProvider\" android:exported=\"false\" />\n"
        "// Parameterise every query: db.query(t, cols, \"id = ?\", new String[]{ id }, ...);"
    ),
    "exported_components": (
        "// Restrict the exported component.\n"
        "<activity android:name=\".COMPONENT\" android:exported=\"false\" />\n"
        "// If it must be exported, require a signature-level permission and validate every extra."
    ),
}
TID = {
    "ssl_trustmanagers": ("ssl-pinning-universal", "xml"),
    "cleartext_endpoints": ("ssl-pinning-universal", "xml"),
    "hardcoded_secrets": ("crypto-key-logger", "java"),
    "crypto_misuse": ("crypto-key-logger", "java"),
    "sensitive_storage": ("sharedprefs-dump", "java"),
    "root_detection": ("root-detection-paths", "java"),
    "javascript_interfaces": ("webview-js-interface", "java"),
    "content_provider": ("content-provider-query-hook", "java"),
    "exported_components": ("intent-activity-logger", "xml"),
}


def _mk(store: RagStore, category: str, finding: dict[str, Any], cot: str) -> dict[str, Any]:
    tid, lang = TID[category]
    # SQLite storage uses the sqlite hook instead of the sharedprefs dump.
    if category == "sensitive_storage" and finding.get("store") == "SQLite":
        tid = "sqlite-query-hook"
    return _example(store, finding, cot, tid, REM[category], lang)


# -- InsecureBankv2 (TRAIN) -------------------------------------------------
def insecurebank_examples(store: RagStore) -> list[dict[str, Any]]:
    P = "com.android.insecurebankv2"
    rows = [
        ("ssl_trustmanagers", {"category": "ssl_trustmanagers", "class": f"{P}.DoLogin",
            "method": "checkServerTrusted", "insecure": True,
            "evidence": "DoLogin installs a TrustManager whose checkServerTrusted is empty, accepting any certificate."},
         f"{P}.DoLogin accepts any TLS certificate, so a proxy can read the login traffic. I confirm with a permissive "
         "TrustManager hook, then remove the custom manager and pin via network_security_config."),
        ("hardcoded_secrets", {"category": "hardcoded_secrets", "class": f"{P}.CryptoClass",
            "name": "key", "secret_type": "crypto_key", "value_preview": "This is the super secret key 123"},
         f"A crypto key constant is compiled into {P}.CryptoClass and shipped in the APK, so anyone decompiling the app "
         "reads it. I log its use at runtime, then rotate it and resolve secrets from a backend."),
        ("crypto_misuse", {"category": "crypto_misuse", "class": f"{P}.CryptoClass",
            "algorithm": "AES", "mode": "ECB", "evidence": "CryptoClass encrypts with AES/ECB and a static key."},
         f"{P}.CryptoClass uses AES/ECB (ECB leaks plaintext patterns) with a static key. I log the key and plaintext "
         "via Frida, then move to AES-256-GCM with a Keystore key and a random IV."),
        ("sensitive_storage", {"category": "sensitive_storage", "class": f"{P}.LoginActivity",
            "method": "saveCreds", "store": "SharedPreferences", "encrypted": False,
            "evidence": "Username/password saved to SharedPreferences in cleartext."},
         f"{P}.LoginActivity writes credentials to SharedPreferences unencrypted, readable from a backup or a rooted "
         "device. I trace the write, then switch to EncryptedSharedPreferences backed by the Keystore."),
        ("sensitive_storage", {"category": "sensitive_storage", "class": f"{P}.DoTransfer",
            "store": "ExternalStorage", "encrypted": False,
            "evidence": "Transfer details written to external storage, world-readable."},
         f"{P}.DoTransfer persists data to external storage, which any app can read. I capture the write at runtime, "
         "then move it to app-private encrypted storage and set allowBackup=false."),
        ("sensitive_storage", {"category": "sensitive_storage", "class": f"{P}.PostLogin",
            "store": "File", "encrypted": False,
            "evidence": "Account statement written to a world-readable file / logged in cleartext."},
         f"{P}.PostLogin writes a statement to a cleartext file, leaking account data. I trace the write, then encrypt "
         "at rest and never log sensitive values."),
        ("cleartext_endpoints", {"category": "cleartext_endpoints", "class": f"{P}.PostLogin",
            "url": "http://192.168.1.1:8888/login"},
         f"{P}.PostLogin calls a plain http:// endpoint, so credentials travel unencrypted and can be read or modified. "
         "I intercept to confirm, then require HTTPS and disable cleartext traffic."),
        ("root_detection", {"category": "root_detection", "class": f"{P}.PostLogin",
            "method": "showRootStatus", "evidence": "Root check only tests the su binary path."},
         f"{P}.PostLogin's root check reads a static su path, which Frida hides by hooking File.exists. I bypass it, then "
         "note root detection is defence-in-depth and move trust server-side."),
        ("content_provider", {"category": "content_provider",
            "authority": f"{P}.TrackUserContentProvider", "exported": True,
            "uris": [f"content://{P}.TrackUserContentProvider/trackerusers"]},
         f"The provider {P}.TrackUserContentProvider is exported and builds SQL from caller input, so `adb shell content "
         "query` can inject SQL. I fuzz the selection, then set exported=false and parameterise queries."),
    ]
    exp = [
        ("PostLogin", "activity"), ("DoTransfer", "activity"), ("ViewStatement", "activity"),
        ("ChangePassword", "activity"), ("MyBroadCastReceiver", "receiver"),
    ]
    for name, typ in exp:
        rows.append(("exported_components", {"category": "exported_components", "type": typ,
            "name": f"{P}.{name}", "exported": True, "permission": None},
         f"{P}.{name} is an exported {typ} with no permission, so another app can launch it with crafted extras and skip "
         "checks. I drive it via an intent to confirm, then set exported=false or require a signature permission."))
    return [_mk(store, c, f, cot) for (c, f, cot) in rows]


# -- AndroGoat (EVAL / held-out real app) -----------------------------------
def androgoat_examples(store: RagStore) -> list[dict[str, Any]]:
    P = "owasp.sat.agoat"
    rows = [
        ("ssl_trustmanagers", {"category": "ssl_trustmanagers", "class": f"{P}.NetworkConnectionClass",
            "method": "checkServerTrusted", "insecure": True,
            "evidence": "NetworkConnectionClass trusts all certificates."},
         f"{P}.NetworkConnectionClass accepts any certificate, enabling TLS interception. I confirm with a permissive "
         "TrustManager hook, then use the platform default plus pinning."),
        ("hardcoded_secrets", {"category": "hardcoded_secrets", "class": f"{P}.HardCodeActivity",
            "name": "apiKey", "secret_type": "api_key", "value_preview": "demo-hardcoded-api-key"},
         f"An apiKey constant is compiled into {P}.HardCodeActivity and shipped in the APK. I log its use, then rotate it "
         "and fetch it from a backend."),
        ("hardcoded_secrets", {"category": "hardcoded_secrets", "class": f"{P}.HardCodeNativeActivity",
            "name": "secretNative", "secret_type": "crypto_key", "value_preview": "native-lib-secret"},
         f"{P}.HardCodeNativeActivity exposes a secret from a native lib; strings in the .so still leak it. I trace the "
         "JNI call, then gate the secret behind server attestation."),
        ("javascript_interfaces", {"category": "javascript_interfaces", "class": f"{P}.WebViewActivity",
            "webview": "webView", "interface_name": "AndroidBridge", "javascript_enabled": True},
         f"{P}.WebViewActivity exposes AndroidBridge to JavaScript with JS enabled; untrusted content can call native "
         "methods. I enumerate the bridge, then remove it or restrict to bundled content."),
        ("sensitive_storage", {"category": "sensitive_storage", "class": f"{P}.InsecureDataStorage1Activity",
            "store": "SharedPreferences", "encrypted": False,
            "evidence": "Credentials saved to SharedPreferences in cleartext."},
         f"{P}.InsecureDataStorage1Activity stores credentials in cleartext SharedPreferences. I trace the write, then "
         "use EncryptedSharedPreferences."),
        ("sensitive_storage", {"category": "sensitive_storage", "class": f"{P}.InsecureDataStorage2Activity",
            "store": "SQLite", "encrypted": False,
            "evidence": "Credentials stored in an unencrypted SQLite database."},
         f"{P}.InsecureDataStorage2Activity writes to an unencrypted SQLite DB. I hook the query to read it, then move to "
         "SQLCipher with a Keystore key."),
        ("sensitive_storage", {"category": "sensitive_storage", "class": f"{P}.InsecureDataStorage3Activity",
            "store": "File", "encrypted": False,
            "evidence": "Credentials written to a cleartext file."},
         f"{P}.InsecureDataStorage3Activity writes credentials to a cleartext file. I trace the write, then encrypt at "
         "rest and disable backup."),
        ("crypto_misuse", {"category": "crypto_misuse", "class": f"{P}.CryptoActivity",
            "algorithm": "DES", "mode": "ECB", "evidence": "CryptoActivity uses DES/ECB."},
         f"{P}.CryptoActivity uses DES/ECB, a broken cipher. I log the key and plaintext, then move to AES-256-GCM with a "
         "Keystore key."),
        ("root_detection", {"category": "root_detection", "class": f"{P}.RootDetectionActivity",
            "method": "isRooted", "evidence": "Root check tests static su paths only."},
         f"{P}.RootDetectionActivity checks static su paths, which Frida hides. I bypass it, then rely on server-side "
         "attestation."),
        ("exported_components", {"category": "exported_components", "type": "activity",
            "name": f"{P}.DeepLinkActivity", "exported": True, "permission": None,
            "deeplink_schemes": ["agoat"]},
         f"{P}.DeepLinkActivity is exported with a custom scheme, so another app can drive it with crafted data. I launch "
         "it via an intent, then set exported=false or validate the deep link strictly."),
        ("exported_components", {"category": "exported_components", "type": "activity",
            "name": f"{P}.AccessControlActivity", "exported": True, "permission": None},
         f"{P}.AccessControlActivity is exported with no permission, so its protected screen can be reached directly. I "
         "launch it to confirm, then gate it behind authentication and set exported=false."),
    ]
    return [_mk(store, c, f, cot) for (c, f, cot) in rows]


# -- Negative / secure examples (TRAIN) - teach restraint --------------------
def negative_examples(store: RagStore) -> list[dict[str, Any]]:
    rows = [
        ("ssl_trustmanagers", {"category": "ssl_trustmanagers", "class": "com.acme.banking.ApiClient",
            "method": "checkServerTrusted", "insecure": False,
            "evidence": "No custom TrustManager; uses the platform default plus pinning in network_security_config."},
         "com.acme.banking.ApiClient keeps the platform certificate validation and adds pinning, so there is nothing to "
         "exploit.",
         "Certificate validation is intact and pinned via network_security_config."),
        ("sensitive_storage", {"category": "sensitive_storage", "class": "com.acme.banking.SessionStore",
            "store": "SharedPreferences", "encrypted": True,
            "evidence": "Uses EncryptedSharedPreferences with a Keystore MasterKey."},
         "com.acme.banking.SessionStore encrypts data at rest with a Keystore-backed key, so a backup or rooted read "
         "yields ciphertext only.",
         "Data at rest is encrypted with EncryptedSharedPreferences + Android Keystore."),
        ("crypto_misuse", {"category": "crypto_misuse", "class": "com.acme.banking.VaultCipher",
            "algorithm": "AES", "mode": "GCM",
            "evidence": "AES-256-GCM with a random per-message IV and a Keystore key."},
         "com.acme.banking.VaultCipher uses AES-256-GCM with a random IV and a Keystore key - modern authenticated "
         "encryption, nothing to downgrade.",
         "Strong authenticated encryption (AES-256-GCM, random IV, Keystore key) is already in use."),
        ("exported_components", {"category": "exported_components", "type": "activity",
            "name": "com.acme.banking.ShareActivity", "exported": True, "permission": "signature",
            "evidence": "Exported but guarded by a signature-level permission and validates all extras."},
         "com.acme.banking.ShareActivity is exported but requires a signature-level permission and validates its extras, "
         "so other apps cannot drive it.",
         "Export is intentional and safely gated by a signature-level permission with strict extra validation."),
        ("insecure_logging", {"category": "insecure_logging", "class": "com.acme.banking.AuthLogger",
            "method": "onLogin",
            "evidence": "Logs only a non-sensitive event id, and all Log calls are stripped from release by R8."},
         "com.acme.banking.AuthLogger logs no secrets and release builds strip logging, so there is nothing to recover "
         "from logcat.",
         "Logging is non-sensitive and removed from release builds (R8 assumenosideeffects)."),
        ("clipboard_exposure", {"category": "clipboard_exposure", "class": "com.acme.banking.OtpView",
            "evidence": "OTP clip is marked IS_SENSITIVE and cleared after a short timeout; secrets never persist on the clipboard."},
         "com.acme.banking.OtpView marks the clip sensitive and clears it quickly, so other apps cannot harvest it from "
         "the clipboard.",
         "Clipboard use is marked IS_SENSITIVE and auto-cleared; no lasting exposure."),
        ("hostname_verification", {"category": "hostname_verification", "class": "com.acme.banking.HttpClientFactory",
            "method": "verify", "insecure": False,
            "evidence": "No custom HostnameVerifier; relies on the platform default, which checks the hostname."},
         "com.acme.banking.HttpClientFactory keeps the default hostname verification, so a wrong-host certificate is "
         "rejected - nothing to bypass.",
         "Default platform hostname verification is in effect (no all-accepting verifier)."),
        ("insecure_biometric", {"category": "insecure_biometric", "class": "com.acme.banking.BiometricGate",
            "method": "onAuthenticationSucceeded",
            "evidence": "Biometric auth is bound to a Keystore CryptoObject, so a callback bypass cannot unlock the key."},
         "com.acme.banking.BiometricGate ties the prompt to a CryptoObject, so forcing the success callback yields no "
         "usable key.",
         "Biometric auth is CryptoObject-bound to the Keystore; a boolean bypass is useless."),
    ]
    return [_secure_example(store, f, cot, note) for (c, f, cot, note) in rows]


if __name__ == "__main__":
    import json, os
    store = RagStore()
    allrows = insecurebank_examples(store) + androgoat_examples(store) + negative_examples(store)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "real_examples.preview.jsonl")
    with open(out, "w", encoding="utf-8") as f:
        for r in allrows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"insecurebank={len(insecurebank_examples(store))} androgoat={len(androgoat_examples(store))} "
          f"negatives={len(negative_examples(store))} -> {out}")
