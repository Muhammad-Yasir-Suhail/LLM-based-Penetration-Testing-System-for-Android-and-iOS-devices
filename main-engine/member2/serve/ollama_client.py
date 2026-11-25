"""Local inference client for the fine-tuned Qwen2.5-Coder model.

Step 2 (deployment side) of Member 2 (feature/finetune-ptg-eval).

Sends a prompt built by ``rag.prompt_builder`` to a locally-running (or ngrok-tunnelled)
Ollama server and returns the model's analysis for one AST finding. Uses only the standard
library, so it runs on the air-gapped pentest PC with no extra dependencies.

Set the endpoint with ``OLLAMA_HOST`` (default ``http://localhost:11434``) and the model
with ``OLLAMA_MODEL`` (default ``pentest-qwen``). A ``--mock`` mode returns a deterministic
stub so the pipeline and tests run without a model present.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from member2.rag.prompt_builder import PromptBuilder

DEFAULT_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "pentest-qwen")


class OllamaClient:
    def __init__(self, host: str = DEFAULT_HOST, model: str = DEFAULT_MODEL, timeout: int = 120):
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout

    def available(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.host}/api/tags", timeout=5) as r:
                return r.status == 200
        except Exception:
            return False

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.2) -> str:
        payload = json.dumps(
            {"model": self.model, "messages": messages, "stream": False,
             "options": {"temperature": temperature}}
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.host}/api/chat", data=payload, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        return data.get("message", {}).get("content", "")


def analyse_finding(
    finding: dict[str, Any],
    client: OllamaClient | None = None,
    builder: PromptBuilder | None = None,
    mock: bool = False,
) -> dict[str, Any]:
    """Build a prompt for one finding and return the model's answer (or a mock)."""
    builder = builder or PromptBuilder()
    messages = builder.build_messages(finding)
    if mock or client is None or not client.available():
        return {
            "finding": finding,
            "model": "mock",
            "answer": _mock_answer(finding, builder),
            "used_model": False,
        }
    answer = client.chat(messages)
    return {"finding": finding, "model": client.model, "answer": answer, "used_model": True}


def _mock_answer(finding: dict[str, Any], builder: PromptBuilder) -> str:
    """Deterministic offline stand-in built from the retrieved context (no model needed)."""
    ctx = builder._context_block(finding, k_frida=1, k_owasp=1)
    return (
        "[MOCK] No Ollama server reachable; returning retrieved context only.\n"
        f"Finding category: {finding.get('category')}\n\n{ctx}"
    )


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Query the fine-tuned pentest model for one finding")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--mock", action="store_true", help="skip the server and return the retrieved context")
    ap.add_argument("--schema", help="app_schema.json; analyse its first finding")
    args = ap.parse_args()

    if args.schema:
        with open(args.schema, "r", encoding="utf-8") as f:
            schema = json.load(f)
        finding = PromptBuilder().findings_from_schema(schema)[0]
    else:
        finding = {
            "category": "crypto_misuse",
            "class": "com.example.app.CryptoHelper",
            "algorithm": "DES",
            "mode": "ECB",
            "evidence": "DES/ECB with a static key.",
        }

    client = OllamaClient(args.host, args.model)
    print(f"Ollama reachable: {client.available()}")
    result = analyse_finding(finding, client=client, mock=args.mock)
    print(f"\n[model={result['model']}, used_model={result['used_model']}]\n")
    print(result["answer"][:2000])
