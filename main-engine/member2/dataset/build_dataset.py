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
        "cleartext_endpoints": "MASVS-NETWORK-2",
        "hardcoded_secrets": "MASVS-STORAGE-1",
        "sensitive_storage": "MASVS-STORAGE-1",
        "crypto_misuse": "MASVS-CRYPTO-1",
        "root_detection": "MASVS-RESILIENCE-1",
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
    remediation = (
        "// Root detection is defence-in-depth, not a security boundary.\n"
        "// 1. Combine multiple signals (SafetyNet / Play Integrity attestation server-side).\n"
        "// 2. Never gate sensitive server actions on a client-only root check.\n"
        "// 3. Encrypt local data with Keystore so a rooted device still cannot trivially read it."
    )
    return _example(store, finding, cot, "root-detection-paths", remediation, "java")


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
    "root_detection": gen_root,
    "hardcoded_secrets": gen_secret,
    "crypto_misuse": gen_crypto,
    "sensitive_storage": gen_storage,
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
