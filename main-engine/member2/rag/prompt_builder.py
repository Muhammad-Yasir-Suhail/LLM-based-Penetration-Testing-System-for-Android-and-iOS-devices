"""Few-shot Chain-of-Thought prompt assembly.

Step 3 (part 2) of Member 2 (feature/finetune-ptg-eval).

Given one AST finding (from ``app_schema.json``) or a PTG task node, the builder:
  1. maps it to retrieval tags,
  2. pulls the most relevant Frida templates and OWASP MASVS vectors from the RAG store,
  3. injects a few verified few-shot CoT examples,
  4. emits a chat-style prompt (system + user messages) for the fine-tuned Qwen2.5-Coder
     model served locally via Ollama.

The output asks the model for grounded reasoning plus a Frida hook and a source-code
remediation patch, matching the training target in ``dataset/dataset_ast_hooks.jsonl``.
"""

from __future__ import annotations

import json
from typing import Any

from .store import Document, RagStore

SYSTEM_PROMPT = (
    "You are the Main Engine's autonomous mobile application penetration-testing assistant. "
    "You receive a single static-analysis finding extracted from an Android APK and must "
    "respond with: (1) concise Chain-of-Thought reasoning grounded ONLY in the provided "
    "finding and context, (2) a working Frida JavaScript hook that dynamically verifies or "
    "exploits the issue, and (3) a concrete source-code remediation patch. "
    "Cite the relevant OWASP MASVS control. Never invent class, method, or URI names that are "
    "not present in the finding or context. If information is missing, say so explicitly."
)

# Which app_schema finding category maps to which retrieval tags.
CATEGORY_TAGS: dict[str, list[str]] = {
    "ssl_trustmanagers": ["ssl_pinning", "network", "trustmanager"],
    "root_detection": ["root_detection", "resilience", "frida"],
    "hardcoded_secrets": ["hardcoded_secret", "secrets", "storage"],
    "crypto_misuse": ["weak_crypto", "crypto", "cipher"],
    "sensitive_storage": ["insecure_storage", "storage", "sharedpreferences", "sqlite"],
    "javascript_interfaces": ["webview", "javascriptinterface", "platform"],
    "webviews": ["webview", "platform"],
    "cleartext_endpoints": ["network", "cleartext", "api"],
    "content_provider": ["content_provider", "sqli", "platform"],
    "exported_components": ["platform", "exported_component", "intent"],
}


def finding_to_query(finding: dict[str, Any]) -> list[str]:
    """Build retrieval tags from a finding's category plus any salient fields."""
    category = finding.get("category", "")
    tags = list(CATEGORY_TAGS.get(category, []))
    for key in ("algorithm", "mode", "store", "secret_type", "technique"):
        val = finding.get(key)
        if isinstance(val, str) and val:
            tags.append(val.lower())
    return tags or [category or "recon"]


class PromptBuilder:
    def __init__(self, store: RagStore | None = None, few_shot: list[dict[str, Any]] | None = None):
        self.store = store or RagStore()
        self.few_shot = few_shot or []

    # -- context ------------------------------------------------------------
    def _context_block(self, finding: dict[str, Any], k_frida: int = 2, k_owasp: int = 1) -> str:
        tags = finding_to_query(finding)
        frida = self.store.retrieve(tags, k=k_frida, kinds=("frida_template",))
        owasp = self.store.retrieve(tags, k=k_owasp, kinds=("owasp_vector",))
        parts: list[str] = []
        if owasp:
            parts.append("# Relevant OWASP MASVS controls")
            for doc, _ in owasp:
                parts.append(f"- {doc.owasp} ({doc.title}): {doc.meta.get('summary', doc.text)}")
                if doc.meta.get("remediation"):
                    parts.append(f"  Remediation guidance: {doc.meta['remediation']}")
        if frida:
            parts.append("\n# Verified Frida hook templates (adapt, do not copy blindly)")
            for doc, _ in frida:
                parts.append(f"## {doc.id} - {doc.title} [{doc.owasp}]\n```javascript\n{doc.body.strip()}\n```")
        return "\n".join(parts)

    def _few_shot_block(self, finding: dict[str, Any], n: int = 1) -> list[dict[str, str]]:
        """Pick up to n few-shot examples, preferring the same category."""
        if not self.few_shot:
            return []
        category = finding.get("category")
        same = [e for e in self.few_shot if e.get("input", {}).get("category") == category]
        chosen = (same + [e for e in self.few_shot if e not in same])[:n]
        msgs: list[dict[str, str]] = []
        for ex in chosen:
            msgs.append({"role": "user", "content": self._user_text(ex["input"], ex.get("context", ""))})
            out = ex.get("output", {})
            answer = ex.get("cot", "")
            if out.get("frida_hook"):
                answer += f"\n\nFrida hook:\n```javascript\n{out['frida_hook']}\n```"
            if out.get("remediation"):
                answer += f"\n\nRemediation:\n```java\n{out['remediation']}\n```"
            msgs.append({"role": "assistant", "content": answer.strip()})
        return msgs

    # -- assembly -----------------------------------------------------------
    @staticmethod
    def _user_text(finding: dict[str, Any], context: str) -> str:
        body = [
            "Analyse this static-analysis finding and produce reasoning, a Frida hook, and a remediation patch.",
            "",
            "## Finding",
            "```json",
            json.dumps(finding, indent=2),
            "```",
        ]
        if context:
            body += ["", "## Context", context]
        return "\n".join(body)

    def build_messages(self, finding: dict[str, Any], n_few_shot: int = 1) -> list[dict[str, str]]:
        """Full chat message list for Ollama / OpenAI-style chat completion."""
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages += self._few_shot_block(finding, n=n_few_shot)
        context = self._context_block(finding)
        messages.append({"role": "user", "content": self._user_text(finding, context)})
        return messages

    def build_prompt(self, finding: dict[str, Any], n_few_shot: int = 1) -> str:
        """Flattened single-string prompt (for base completion endpoints)."""
        out = []
        for m in self.build_messages(finding, n_few_shot=n_few_shot):
            out.append(f"<|{m['role']}|>\n{m['content']}")
        out.append("<|assistant|>\n")
        return "\n\n".join(out)

    def findings_from_schema(self, app_schema: dict[str, Any]) -> list[dict[str, Any]]:
        """Flatten an app_schema's findings into individual {category, ...} dicts."""
        flat: list[dict[str, Any]] = []
        for category, items in (app_schema.get("findings", {}) or {}).items():
            for item in items or []:
                flat.append({"category": category, **item})
        for cp in app_schema.get("content_providers", []) or []:
            if cp.get("exported"):
                flat.append({"category": "content_provider", **cp})
        return flat


if __name__ == "__main__":
    import os

    here = os.path.dirname(os.path.abspath(__file__))
    schema_path = os.path.join(here, "..", "interfaces", "samples", "insecurebankv2.app_schema.json")
    with open(schema_path, "r", encoding="utf-8") as f:
        schema = json.load(f)
    pb = PromptBuilder()
    findings = pb.findings_from_schema(schema)
    print(f"Flattened {len(findings)} findings. Example prompt for the first:\n")
    print(pb.build_prompt(findings[0])[:1600])
