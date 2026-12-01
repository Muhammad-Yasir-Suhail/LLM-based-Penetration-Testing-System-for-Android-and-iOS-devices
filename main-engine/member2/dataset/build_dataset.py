"""Fine-tuning dataset builder.

Step 1 of Member 2 (feature/finetune-ptg-eval).

Generates 300-500 high-quality instruction Chain-of-Thought examples
(``dataset_ast_hooks.jsonl``) that map a decompiled AST finding to:
  - grounded CoT reasoning,
  - a valid Frida JavaScript hook (adapted from the verified RAG templates),
  - a concrete source-code remediation patch,
  - the relevant OWASP MASVS control.

Each line is emitted in two linked shapes so it serves both consumers:
  * ``messages``: a system/user/assistant chat triple that Unsloth/Qwen trains on directly;
  * structured ``input`` / ``context`` / ``cot`` / ``output`` fields that
    ``rag.prompt_builder`` can reuse as few-shot examples.

The generator is deterministic (seeded) so the dataset is reproducible, and realistic
variety comes from a pool of fictitious apps and per-category parameter pools rather than
near-duplicate rows.
"""

from __future__ import annotations

import json
import os
import random
from typing import Any, Callable

from member2.rag.prompt_builder import SYSTEM_PROMPT, PromptBuilder
from member2.rag.store import RagStore

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(HERE, "dataset_ast_hooks.jsonl")
EVAL_OUT = os.path.join(HERE, "dataset_ast_hooks.eval.jsonl")

# Fictitious target apps, so examples vary in package/class naming.
APPS = [
    {"pkg": "com.acme.banking", "prefix": "com.acme.banking", "domain": "api.acmebank.com"},
    {"pkg": "io.shopsphere.buyer", "prefix": "io.shopsphere.buyer", "domain": "api.shopsphere.io"},
    {"pkg": "health.vitatrack.patient", "prefix": "health.vitatrack.patient", "domain": "api.vitatrack.health"},
    {"pkg": "com.transitgo.rider", "prefix": "com.transitgo.rider", "domain": "api.transitgo.com"},
    {"pkg": "com.securevault.wallet", "prefix": "com.securevault.wallet", "domain": "api.securevault.app"},
    {"pkg": "org.chatly.messenger", "prefix": "org.chatly.messenger", "domain": "api.chatly.org"},
    {"pkg": "com.fleetlogix.driver", "prefix": "com.fleetlogix.driver", "domain": "api.fleetlogix.com"},
    {"pkg": "com.quicksnap.social", "prefix": "com.quicksnap.social", "domain": "api.quicksnap.com"},
]

# Held-out split by app: the EVAL apps are never used for training, so evaluation on
# them measures real generalisation rather than memorisation.
TRAIN_APPS = APPS[:6]
EVAL_APPS = APPS[6:]

ACTIVITIES = ["LoginActivity", "ProfileActivity", "TransferActivity", "SettingsActivity",
              "PaymentActivity", "AccountActivity", "DashboardActivity", "CheckoutActivity"]
CRYPTO_CLASSES = ["CryptoHelper", "SecurityUtils", "EncryptionManager", "VaultCipher", "TokenCrypto"]
STORAGE_CLASSES = ["PrefManager", "SessionStore", "LocalCache", "CredentialStore", "DataRepository"]


def _body(store: RagStore, template_id: str) -> str:
    for d in store.frida_templates():
        if d.id == template_id:
            return d.body.strip()
    return ""


def _owasp_for(category: str) -> str:
    return {
        "ssl_trustmanagers": "MASVS-NETWORK-1",
        "hostname_verification": "MASVS-NETWORK-1",
        "missing_pinning": "MASVS-NETWORK-1",
        "cleartext_endpoints": "MASVS-NETWORK-2",
        "hardcoded_secrets": "MASVS-STORAGE-1",
        "sensitive_storage": "MASVS-STORAGE-1",
        "insecure_logging": "MASVS-STORAGE-1",
        "clipboard_exposure": "MASVS-STORAGE-1",
        "secrets_in_memory": "MASVS-STORAGE-1",
        "crypto_misuse": "MASVS-CRYPTO-1",
        "keystore_misuse": "MASVS-CRYPTO-1",
        "root_detection": "MASVS-RESILIENCE-1",
        "insecure_biometric": "MASVS-AUTH-2",
        "javascript_interfaces": "MASVS-PLATFORM-2",
        "content_provider": "MASVS-PLATFORM-2",
        "exported_components": "MASVS-PLATFORM-1",
    }[category]


# -- per-category generators ------------------------------------------------
def gen_ssl(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(ACTIVITIES)}"
    finding = {
        "category": "ssl_trustmanagers",
        "class": cls,
        "method": "checkServerTrusted",
        "insecure": True,
        "evidence": "Custom X509TrustManager overrides checkServerTrusted with an empty body, accepting any certificate.",
    }
    cot = (
        f"The AST shows {cls}.checkServerTrusted is empty, so the app accepts any TLS certificate. "
        "This defeats certificate validation and lets a proxy read HTTPS traffic. "
        "I will confirm it dynamically by installing a permissive TrustManager with Frida so Mitmproxy "
        "can intercept, then recommend removing the custom TrustManager and pinning via network_security_config."
    )
    remediation = (
        "<!-- res/xml/network_security_config.xml -->\n"
        "<network-security-config>\n"
        "  <base-config cleartextTrafficPermitted=\"false\">\n"
        f"    <domain-config>\n      <domain includeSubdomains=\"true\">{app['domain']}</domain>\n"
        "      <pin-set>\n        <pin digest=\"SHA-256\">BASE64_PIN_OF_LEAF_CERT</pin>\n      </pin-set>\n"
        "    </domain-config>\n  </base-config>\n</network-security-config>\n"
        "// Delete the custom X509TrustManager; rely on the platform default + pinning above."
    )
    return _example(store, finding, cot, "ssl-pinning-universal", remediation, "xml")


def gen_root(store, app, rng) -> dict[str, Any]:
    # Two real-world shapes: a hand-rolled path check, or the RootBeer library.
    use_rootbeer = rng.random() < 0.5
    if use_rootbeer:
        cls = f"{app['prefix']}.SecurityGate"
        finding = {
            "category": "root_detection",
            "class": cls,
            "method": "isRooted",
            "library": "RootBeer",
            "evidence": "Uses the RootBeer library (RootBeer.isRooted) as the only root gate.",
        }
        cot = (
            f"{cls}.isRooted delegates to the RootBeer library, whose individual checks (isRootedWithoutBusyBoxCheck, "
            "checkForBinary) are well-known and hookable. I will force each to return false with Frida to pass the gate, "
            "then note root detection is defence-in-depth, not a boundary."
        )
        tid = "rootbeer-bypass"
    else:
        cls = f"{app['prefix']}.RootCheck"
        finding = {
            "category": "root_detection",
            "class": cls,
            "method": "isDeviceRooted",
            "evidence": "Root check only tests for /system/app/Superuser.apk and the su binary path.",
        }
        cot = (
            f"{cls}.isDeviceRooted relies on static file paths, which Frida can hide by hooking File.exists "
            "and Runtime.exec. I will bypass it to reach the protected flow, and note that root detection is "
            "defence-in-depth: the real fix is to not trust the client and to protect data assuming a rooted device."
        )
        tid = "root-detection-paths"
    remediation = (
        "// Root detection is defence-in-depth, not a security boundary.\n"
        "// 1. Combine multiple signals (SafetyNet / Play Integrity attestation server-side).\n"
        "// 2. Never gate sensitive server actions on a client-only root check.\n"
        "// 3. Encrypt local data with Keystore so a rooted device still cannot trivially read it."
    )
    return _example(store, finding, cot, tid, remediation, "java")


def gen_secret(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(CRYPTO_CLASSES)}"
    stype = rng.choice(["api_key", "password", "token", "crypto_key"])
    finding = {
        "category": "hardcoded_secrets",
        "class": cls,
        "name": rng.choice(["apiKey", "secretToken", "masterKey", "adminPass"]),
        "secret_type": stype,
        "value_preview": rng.choice(["AIzaSyB-Demo_9f2b", "sk_live_demo_abcd", "P@ssw0rd123", "base-secret-string"]),
    }
    cot = (
        f"A {stype} is compiled into {cls} and shipped in the APK, so anyone who decompiles the app can read it. "
        "I will log its use at runtime to prove exploitability, then recommend removing it from source, rotating it, "
        "and resolving it from a secured backend or the NDK rather than a Java constant."
    )
    remediation = (
        "// Remove the constant from source and rotate the exposed value immediately.\n"
        "// Fetch short-lived secrets from an authenticated backend at runtime:\n"
        "String token = secureApi.fetchEphemeralToken(userSession); // never a compiled constant\n"
        "// For keys that must ship, store in the NDK and gate behind Play Integrity attestation."
    )
    return _example(store, finding, cot, "crypto-key-logger", remediation, "java")


def gen_crypto(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(CRYPTO_CLASSES)}"
    algo, mode = rng.choice([("DES", "ECB"), ("AES", "ECB"), ("RC4", None), ("AES", "CBC")])
    finding = {
        "category": "crypto_misuse",
        "class": cls,
        "algorithm": algo,
        "mode": mode,
        "evidence": f"{algo}{('/' + mode) if mode else ''} used for local encryption with a static key/IV.",
    }
    cot = (
        f"{cls} uses {algo}{('/' + mode) if mode else ''}, which is weak"
        + (" (ECB leaks plaintext patterns)" if mode == 'ECB' else "")
        + ". I will log the key and plaintext via Frida to confirm, then recommend AES-256-GCM with a random "
        "IV and a Keystore-managed key."
    )
    remediation = (
        "// Replace weak crypto with AES-256-GCM and a Keystore key.\n"
        "KeyGenParameterSpec spec = new KeyGenParameterSpec.Builder(\"app_key\",\n"
        "    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)\n"
        "    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)\n"
        "    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)\n"
        "    .setKeySize(256).build();\n"
        "// Use a fresh 12-byte random IV per message; never a static IV or key."
    )
    return _example(store, finding, cot, "crypto-key-logger", remediation, "java")


def gen_storage(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(STORAGE_CLASSES)}"
    stype = rng.choice(["SharedPreferences", "SQLite", "File", "ExternalStorage"])
    tid = "sqlite-query-hook" if stype == "SQLite" else "sharedprefs-dump"
    finding = {
        "category": "sensitive_storage",
        "class": cls,
        "method": rng.choice(["saveCreds", "storeSession", "writeToken", "persistUser"]),
        "store": stype,
        "encrypted": False,
        "evidence": f"Credentials written to {stype} in cleartext.",
    }
    cot = (
        f"{cls} persists credentials to {stype} without encryption, so a backup or a rooted device can read them. "
        "I will trace the write at runtime to capture the value, then recommend EncryptedSharedPreferences "
        "(or SQLCipher for databases) backed by the Android Keystore."
    )
    remediation = (
        "// Encrypt at rest with Jetpack Security.\n"
        "MasterKey key = new MasterKey.Builder(context)\n"
        "    .setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build();\n"
        "SharedPreferences prefs = EncryptedSharedPreferences.create(context, \"secure_prefs\", key,\n"
        "    PrefKeyEncryptionScheme.AES256_SIV, PrefValueEncryptionScheme.AES256_GCM);\n"
        "// For databases use SQLCipher; set android:allowBackup=\"false\"."
    )
    return _example(store, finding, cot, tid, remediation, "java")


def gen_jsinterface(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.WebViewActivity"
    finding = {
        "category": "javascript_interfaces",
        "class": cls,
        "webview": "webView",
        "interface_name": rng.choice(["AndroidBridge", "NativeApi", "JSInterface", "AppBridge"]),
        "javascript_enabled": True,
    }
    cot = (
        f"{cls} exposes a native object to JavaScript via addJavascriptInterface with JS enabled. "
        "If the WebView loads untrusted content, attacker JS can call native methods. I will enumerate the bridge "
        "at runtime, then recommend removing the interface or restricting it to trusted, locally-bundled content."
    )
    remediation = (
        "// Do not expose native objects to untrusted web content.\n"
        "webView.getSettings().setJavaScriptEnabled(false); // enable only if essential\n"
        "// If a bridge is required, load only app-bundled HTTPS content and annotate\n"
        "// every exposed method with @JavascriptInterface, validating all arguments."
    )
    return _example(store, finding, cot, "webview-js-interface", remediation, "java")


def gen_cleartext(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(ACTIVITIES)}"
    finding = {
        "category": "cleartext_endpoints",
        "class": cls,
        "url": f"http://{app['domain']}/{rng.choice(['login', 'pay', 'sync', 'profile'])}",
    }
    cot = (
        f"{cls} calls a plain http:// endpoint, so credentials and tokens travel unencrypted and can be read or "
        "modified on the network. I will intercept it to confirm, then recommend HTTPS everywhere and disabling "
        "cleartext traffic in the manifest."
    )
    remediation = (
        "// Move every endpoint to HTTPS and forbid cleartext.\n"
        "<application android:usesCleartextTraffic=\"false\" ... />\n"
        f"// Change the base URL to https://{app['domain']}/ and enforce TLS 1.2+."
    )
    return _example(store, finding, cot, "ssl-pinning-universal", remediation, "xml")


def gen_content_provider(store, app, rng) -> dict[str, Any]:
    authority = f"{app['prefix']}.UserProvider"
    finding = {
        "category": "content_provider",
        "authority": authority,
        "exported": True,
        "uris": [f"content://{authority}/users"],
    }
    cot = (
        f"The provider {authority} is exported and its query builds SQL from caller input, so another app or "
        "`adb shell content query` can inject SQL. I will fuzz the selection with injection vectors, then recommend "
        "exported=false plus parameterised queries."
    )
    remediation = (
        "// Lock down the provider.\n"
        "<provider android:name=\".UserProvider\" android:exported=\"false\" />\n"
        "// Use selectionArgs, never string concatenation:\n"
        "db.query(\"users\", cols, \"id = ?\", new String[]{ id }, null, null, null);"
    )
    return _example(store, finding, cot, "content-provider-query-hook", remediation, "java")


def gen_exported(store, app, rng) -> dict[str, Any]:
    name = f"{app['prefix']}.{rng.choice(ACTIVITIES)}"
    finding = {
        "category": "exported_components",
        "type": "activity",
        "name": name,
        "exported": True,
        "permission": None,
        "deeplink_schemes": [rng.choice(["bank", "pay", "app", "go"])],
    }
    cot = (
        f"{name} is exported with no permission and a custom deep-link scheme, so another app can launch it and "
        "pass crafted extras, potentially skipping authentication. I will drive it via an intent to confirm, then "
        "recommend exported=false or a signature permission and strict extra validation."
    )
    remediation = (
        "// Restrict the exported component.\n"
        f"<activity android:name=\".{name.split('.')[-1]}\" android:exported=\"false\" />\n"
        "// If it must be exported, require a signature-level permission and validate every intent extra."
    )
    return _example(store, finding, cot, "intent-activity-logger", remediation, "xml")


def gen_hostname(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(['ApiClient', 'HttpClientFactory', 'NetworkModule'])}"
    finding = {
        "category": "hostname_verification",
        "class": cls,
        "method": "verify",
        "evidence": "Custom HostnameVerifier.verify returns true for every host, so any certificate's hostname is accepted.",
    }
    cot = (
        f"{cls}.verify accepts all hostnames, so a valid-but-wrong-host certificate still passes and a proxy can MITM. "
        "I will hook the verifier to confirm, then remove it and rely on the platform default."
    )
    remediation = (
        "// Delete the all-accepting HostnameVerifier.\n"
        "// Use the platform default (OkHttp/HttpsURLConnection verify the hostname automatically),\n"
        "// and pin the leaf certificate in network_security_config."
    )
    return _example(store, finding, cot, "hostname-verifier-bypass", remediation, "java")


def gen_pinning(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.NetworkModule"
    finding = {
        "category": "missing_pinning",
        "class": cls,
        "library": "OkHttp",
        "evidence": "OkHttpClient is built with no CertificatePinner, so any CA-trusted (or user-installed) cert is accepted.",
    }
    cot = (
        f"{cls} builds an OkHttpClient without a CertificatePinner, so a user-installed or rogue CA can intercept TLS. "
        "I will hook the pinner check to show traffic flows, then add a CertificatePinner for the API host."
    )
    remediation = (
        "// Pin the API certificate with OkHttp.\n"
        "CertificatePinner pinner = new CertificatePinner.Builder()\n"
        f"    .add(\"{app['domain']}\", \"sha256/BASE64_PIN_OF_LEAF\")\n"
        "    .build();\n"
        "OkHttpClient client = new OkHttpClient.Builder().certificatePinner(pinner).build();"
    )
    return _example(store, finding, cot, "okhttp-cert-pinner", remediation, "java")


def gen_logging(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(ACTIVITIES)}"
    leaked = rng.choice(["the session token", "the user password", "the auth header", "card PAN digits"])
    finding = {
        "category": "insecure_logging",
        "class": cls,
        "method": rng.choice(["onLogin", "onResponse", "saveSession"]),
        "evidence": f"Log.d prints {leaked} to logcat, readable by other apps on older APIs and in bug reports.",
    }
    cot = (
        f"{cls} logs {leaked} via Log.d, which lands in logcat and crash/bug reports. I will intercept Log calls at "
        "runtime to capture it, then strip sensitive logging and disable debug logs in release builds."
    )
    remediation = (
        "// Never log secrets. Remove the statement and gate any debug logging.\n"
        "if (BuildConfig.DEBUG) Log.d(TAG, \"...non-sensitive only...\");\n"
        "// Strip logs in release with a ProGuard/R8 rule: -assumenosideeffects class android.util.Log { *; }"
    )
    return _example(store, finding, cot, "logcat-interceptor", remediation, "java")


def gen_clipboard(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(['LoginActivity', 'PasswordActivity', 'WalletActivity'])}"
    finding = {
        "category": "clipboard_exposure",
        "class": cls,
        "evidence": "Copies a password/OTP to the system clipboard via ClipboardManager.setPrimaryClip; any app can read it.",
    }
    cot = (
        f"{cls} puts a secret on the shared clipboard, which other apps and keyboards can read. I will monitor "
        "ClipboardManager at runtime to capture it, then avoid the clipboard for secrets or mark the clip sensitive."
    )
    remediation = (
        "// Don't place secrets on the shared clipboard. If unavoidable, mark it sensitive and clear it.\n"
        "ClipData clip = ClipData.newPlainText(\"otp\", value);\n"
        "clip.getDescription().getExtras().putBoolean(\"android.content.extra.IS_SENSITIVE\", true);\n"
        "// Clear shortly after: clipboard.setPrimaryClip(ClipData.newPlainText(\"\", \"\"));"
    )
    return _example(store, finding, cot, "clipboard-monitor", remediation, "java")


def gen_keystore(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(CRYPTO_CLASSES)}"
    finding = {
        "category": "keystore_misuse",
        "class": cls,
        "method": "generateKey",
        "evidence": "KeyGenParameterSpec sets no setUserAuthenticationRequired and no StrongBox; the key is usable with no unlock.",
    }
    cot = (
        f"{cls} generates a Keystore key without user-authentication binding or StrongBox, so malware with the app's "
        "uid can use it freely. I will hook key usage to confirm, then require auth binding and StrongBox when available."
    )
    remediation = (
        "// Bind the key to user authentication and prefer StrongBox.\n"
        "new KeyGenParameterSpec.Builder(\"app_key\", PURPOSE_ENCRYPT | PURPOSE_DECRYPT)\n"
        "    .setUserAuthenticationRequired(true)\n"
        "    .setUserAuthenticationParameters(30, AUTH_BIOMETRIC_STRONG)\n"
        "    .setIsStrongBoxBacked(true)   // fall back if unsupported\n"
        "    .setBlockModes(BLOCK_MODE_GCM).setKeySize(256).build();"
    )
    return _example(store, finding, cot, "keystore-usage-hook", remediation, "java")


def gen_biometric(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.BiometricAuth"
    finding = {
        "category": "insecure_biometric",
        "class": cls,
        "method": "onAuthenticationSucceeded",
        "evidence": "BiometricPrompt success is used as a plain boolean gate, not bound to a CryptoObject/Keystore key.",
    }
    cot = (
        f"{cls} treats BiometricPrompt success as a boolean, so hooking onAuthenticationSucceeded (or the callback) "
        "bypasses it without any biometric. I will force the success path with Frida, then bind auth to a CryptoObject "
        "so a bypass cannot unlock the Keystore key."
    )
    remediation = (
        "// Bind biometric auth to a Keystore CryptoObject so a boolean bypass is useless.\n"
        "biometricPrompt.authenticate(promptInfo, new BiometricPrompt.CryptoObject(cipher));\n"
        "// Only the real biometric unlocks the key; verify the signed challenge server-side."
    )
    return _example(store, finding, cot, "biometric-bypass", remediation, "java")


def gen_memory(store, app, rng) -> dict[str, Any]:
    cls = f"{app['prefix']}.{rng.choice(STORAGE_CLASSES)}"
    finding = {
        "category": "secrets_in_memory",
        "class": cls,
        "evidence": "The password/token is held in an immutable String, so it lingers in the heap and can be dumped from memory.",
    }
    cot = (
        f"{cls} keeps a secret in a Java String, which is immutable and stays in the heap until GC, so a memory dump "
        "(or a Frida string scan) recovers it. I will scan memory to confirm, then switch to char[]/byte[] and zero it."
    )
    remediation = (
        "// Keep secrets in mutable buffers and wipe them after use.\n"
        "char[] pw = getPasswordChars();   // not String\n"
        "try { usePassword(pw); } finally { java.util.Arrays.fill(pw, '\\0'); }\n"
        "// Prefer a Keystore CryptoObject so the plaintext secret never sits in app memory."
    )
    return _example(store, finding, cot, "memory-string-search", remediation, "java")


def _example(store, finding, cot, template_id, remediation, lang) -> dict[str, Any]:
    category = finding["category"]
    owasp = _owasp_for(category)
    hook = _body(store, template_id)
    instruction = (
        "Analyse the Android static-analysis finding, reason step by step, and produce a Frida hook that verifies "
        "or exploits it plus a source-code remediation patch. Cite the OWASP MASVS control."
    )
    answer = (
        f"{cot}\n\nOWASP: {owasp}\n\nFrida hook:\n```javascript\n{hook}\n```\n\nRemediation:\n```{lang}\n{remediation}\n```"
    )
    user = (
        f"{instruction}\n\n## Finding\n```json\n{json.dumps(finding, indent=2)}\n```"
    )
    return {
        "category": category,
        "owasp": owasp,
        "instruction": instruction,
        "input": finding,
        "cot": cot,
        "output": {"frida_hook": hook, "remediation": remediation, "owasp": owasp},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
            {"role": "assistant", "content": answer},
        ],
    }


def _secure_example(store, finding, cot, note, lang: str = "java") -> dict[str, Any]:
    """A finding that is actually SECURE: the model should decline to exploit it.

    Teaches restraint (fewer false positives). Keeps the same output schema but marks a
    ``verdict`` of ``secure`` and uses a no-op hook plus a 'maintain this' remediation.
    """
    category = finding["category"]
    owasp = _owasp_for(category)
    hook = "// No exploit required - the control is already satisfied; verification only."
    remediation = f"// SECURE: {note}\n// Maintain this configuration; no change required."
    instruction = (
        "Analyse the Android static-analysis finding, reason step by step, and produce a Frida hook that verifies "
        "or exploits it plus a source-code remediation patch. Cite the OWASP MASVS control."
    )
    answer = (
        f"{cot}\n\nVerdict: SECURE - no exploit needed.\n\nOWASP: {owasp} (satisfied)\n\n"
        f"Frida hook:\n```javascript\n{hook}\n```\n\nRemediation:\n```{lang}\n{remediation}\n```"
    )
    user = f"{instruction}\n\n## Finding\n```json\n{json.dumps(finding, indent=2)}\n```"
    return {
        "category": category,
        "owasp": owasp,
        "instruction": instruction,
        "input": finding,
        "cot": cot,
        "output": {"verdict": "secure", "frida_hook": hook, "remediation": remediation, "owasp": owasp},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
            {"role": "assistant", "content": answer},
        ],
    }


GENERATORS: dict[str, Callable] = {
    "ssl_trustmanagers": gen_ssl,
    "hostname_verification": gen_hostname,
    "missing_pinning": gen_pinning,
    "root_detection": gen_root,
    "hardcoded_secrets": gen_secret,
    "crypto_misuse": gen_crypto,
    "keystore_misuse": gen_keystore,
    "sensitive_storage": gen_storage,
    "insecure_logging": gen_logging,
    "clipboard_exposure": gen_clipboard,
    "secrets_in_memory": gen_memory,
    "insecure_biometric": gen_biometric,
    "javascript_interfaces": gen_jsinterface,
    "cleartext_endpoints": gen_cleartext,
    "content_provider": gen_content_provider,
    "exported_components": gen_exported,
}


def _generate(store: RagStore, n_target: int, rng: random.Random, apps: list[dict]) -> list[dict[str, Any]]:
    """Round-robin the categories across ``apps`` until ``n_target`` balanced examples exist."""
    examples: list[dict[str, Any]] = []
    categories = list(GENERATORS.keys())
    per_cat = max(1, n_target // len(categories))
    for category in categories:
        gen = GENERATORS[category]
        for _ in range(per_cat):
            app = rng.choice(apps)
            examples.append(gen(store, app, rng))
    # top up to exactly n_target with random categories
    while len(examples) < n_target:
        category = rng.choice(categories)
        examples.append(GENERATORS[category](store, rng.choice(apps), rng))
    return examples


def _write(out_path: str, examples: list[dict[str, Any]]) -> None:
    with open(out_path, "w", encoding="utf-8") as f:
        for ex in examples:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")


def _counts(examples: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for ex in examples:
        counts[ex["category"]] = counts.get(ex["category"], 0) + 1
    return counts


def build(n_target: int = 360, seed: int = 1337, out_path: str = DEFAULT_OUT,
          apps: list[dict] | None = None) -> dict[str, Any]:
    """Single-file builder (used by the unit tests). Defaults to the full app pool."""
    rng = random.Random(seed)
    store = RagStore()
    examples = _generate(store, n_target, rng, apps or APPS)
    rng.shuffle(examples)
    _write(out_path, examples)
    return {"count": len(examples), "path": out_path, "by_category": _counts(examples)}


def build_training_and_eval(seed: int = 1337, train_n: int = 360, eval_n: int = 96,
                            train_out: str = DEFAULT_OUT, eval_out: str = EVAL_OUT) -> dict[str, Any]:
    """Canonical builder: a TRAIN split and a held-out EVAL split with disjoint apps.

    TRAIN = synthetic (6 train apps) + real InsecureBankv2 findings + secure/negative cases.
    EVAL  = synthetic (2 unseen apps) + real AndroGoat findings (a real app never trained on).
    """
    from member2.dataset.real_examples import (
        androgoat_examples, insecurebank_examples, negative_examples,
    )
    store = RagStore()

    rng = random.Random(seed)
    train = _generate(store, train_n, rng, TRAIN_APPS)
    train += insecurebank_examples(store)
    train += negative_examples(store)
    rng.shuffle(train)
    _write(train_out, train)

    rng2 = random.Random(seed + 1)
    ev = _generate(store, eval_n, rng2, EVAL_APPS)
    ev += androgoat_examples(store)
    rng2.shuffle(ev)
    _write(eval_out, ev)

    return {
        "train": {"count": len(train), "path": train_out, "by_category": _counts(train)},
        "eval": {"count": len(ev), "path": eval_out, "by_category": _counts(ev)},
    }


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Build the fine-tuning CoT dataset (train + held-out eval)")
    ap.add_argument("-s", "--seed", type=int, default=1337)
    ap.add_argument("--train-n", type=int, default=360, help="synthetic training examples (before real/negative)")
    ap.add_argument("--eval-n", type=int, default=96, help="synthetic held-out eval examples (before real)")
    ap.add_argument("--train-out", default=DEFAULT_OUT)
    ap.add_argument("--eval-out", default=EVAL_OUT)
    ap.add_argument("--single", action="store_true", help="legacy: one balanced file from all apps")
    ap.add_argument("-n", "--num", type=int, default=360, help="(with --single) number of examples")
    ap.add_argument("-o", "--out", default=DEFAULT_OUT, help="(with --single) output path")
    args = ap.parse_args()

    if args.single:
        res = build(args.num, args.seed, args.out)
        print(f"Wrote {res['count']} examples -> {res['path']}")
        print("by category:", json.dumps(res["by_category"], indent=2))
    else:
        res = build_training_and_eval(args.seed, args.train_n, args.eval_n, args.train_out, args.eval_out)
        print(f"TRAIN: {res['train']['count']} -> {res['train']['path']}")
        print("  by category:", json.dumps(res["train"]["by_category"]))
        print(f"EVAL (held out): {res['eval']['count']} -> {res['eval']['path']}")
        print("  by category:", json.dumps(res["eval"]["by_category"]))
