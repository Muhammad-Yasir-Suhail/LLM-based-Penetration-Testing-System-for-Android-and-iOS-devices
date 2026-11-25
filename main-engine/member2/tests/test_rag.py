"""Tests for the RAG store and prompt builder (Step 3)."""

import json
import os

from member2.rag.prompt_builder import PromptBuilder, finding_to_query
from member2.rag.store import RagStore, load_documents

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "interfaces", "samples")


def test_store_loads_required_corpus():
    store = RagStore()
    stats = store.stats()
    # Spec requires 15+ verified Frida templates; we ship 16, plus OWASP vectors.
    assert stats["frida_templates"] >= 15
    assert stats["owasp_vectors"] >= 10


def test_every_template_has_metadata():
    for doc in RagStore().frida_templates():
        assert doc.id and doc.title and doc.owasp
        assert doc.tags, f"{doc.id} has no tags"
        assert doc.body.strip().startswith("//")


def test_retrieval_is_relevant():
    store = RagStore()
    top = store.retrieve("ssl pinning bypass trustmanager", k=1, kinds=("frida_template",))
    assert top and top[0][0].id == "ssl-pinning-universal"

    top = store.retrieve(["insecure_storage", "sharedpreferences"], k=1, kinds=("frida_template",))
    assert top and top[0][0].id == "sharedprefs-dump"


def test_retrieval_respects_kind_filter():
    store = RagStore()
    for doc, _ in store.retrieve("crypto weak", k=3, kinds=("owasp_vector",)):
        assert doc.kind == "owasp_vector"


def test_finding_to_query_maps_category():
    tags = finding_to_query({"category": "crypto_misuse", "algorithm": "DES", "mode": "ECB"})
    assert "weak_crypto" in tags and "des" in tags


def test_prompt_builder_grounds_in_finding():
    with open(os.path.join(SAMPLES, "insecurebankv2.app_schema.json"), "r", encoding="utf-8") as f:
        schema = json.load(f)
    pb = PromptBuilder()
    findings = pb.findings_from_schema(schema)
    assert len(findings) >= 8
    ssl = next(f for f in findings if f["category"] == "ssl_trustmanagers")
    prompt = pb.build_prompt(ssl)
    # The finding's real class name must appear; the SSL template must be retrieved.
    assert "com.android.insecurebankv2.DoLogin" in prompt
    assert "ssl-pinning-universal" in prompt
    assert "MASVS-NETWORK-1" in prompt


def test_build_messages_shape():
    pb = PromptBuilder()
    msgs = pb.build_messages({"category": "sensitive_storage", "class": "X", "store": "SQLite"})
    assert msgs[0]["role"] == "system"
    assert msgs[-1]["role"] == "user"


def test_load_documents_standalone():
    docs = load_documents()
    assert len(docs) >= 25
