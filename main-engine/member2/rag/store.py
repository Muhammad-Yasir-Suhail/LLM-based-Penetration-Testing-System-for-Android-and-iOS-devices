"""Local RAG store for Frida hook templates and OWASP MASVS vectors.

Step 3 (part 1) of Member 2 (feature/finetune-ptg-eval).

Loads the verified Frida templates (``rag/frida_templates/*.js``, metadata parsed from
their ``// @key: value`` headers) and the OWASP MASVS vectors (``rag/owasp_masvs.json``)
into a single in-memory corpus, and retrieves the most relevant documents for a query.

Retrieval is a dependency-free TF-IDF cosine ranker so the store runs offline on any
machine (no embedding model, no network). An optional embedding backend can be plugged
in later via ``Retriever``; the default keeps the module independently testable, which is
the module independence guarantee for Member 2.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(HERE, "frida_templates")
OWASP_PATH = os.path.join(HERE, "owasp_masvs.json")

_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_HEADER_RE = re.compile(r"^//\s*@(\w+):\s*(.*)$")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


@dataclass
class Document:
    """One retrievable unit: a Frida template or an OWASP vector."""

    id: str
    kind: str  # "frida_template" | "owasp_vector"
    title: str
    tags: list[str]
    owasp: str
    text: str  # searchable text (title + desc + tags)
    body: str = ""  # full payload (JS code or remediation)
    applies_to: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)

    def _tokens(self) -> list[str]:
        # tags weighted x3 so a tag match dominates an incidental word match
        return _tokenize(self.text) + _tokenize(" ".join(self.tags)) * 2


def _parse_frida_template(path: str) -> Document:
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    meta: dict[str, str] = {}
    for line in src.splitlines():
        m = _HEADER_RE.match(line.strip())
        if m:
            meta[m.group(1).lower()] = m.group(2).strip()
        elif line.strip() and not line.strip().startswith("//"):
            break
    tags = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
    applies = [t.strip() for t in meta.get("applies_to", "").split(",") if t.strip()]
    title = meta.get("title", os.path.basename(path))
    desc = meta.get("desc", "")
    return Document(
        id=meta.get("id", os.path.splitext(os.path.basename(path))[0]),
        kind="frida_template",
        title=title,
        tags=tags,
        owasp=meta.get("owasp", ""),
        text=f"{title} {desc}",
        body=src,
        applies_to=applies,
        meta={"file": os.path.basename(path)},
    )


def load_documents(templates_dir: str = TEMPLATES_DIR, owasp_path: str = OWASP_PATH) -> list[Document]:
    docs: list[Document] = []
    if os.path.isdir(templates_dir):
        for name in sorted(os.listdir(templates_dir)):
            if name.endswith(".js"):
                docs.append(_parse_frida_template(os.path.join(templates_dir, name)))
    if os.path.isfile(owasp_path):
        with open(owasp_path, "r", encoding="utf-8") as f:
            owasp = json.load(f)
        for v in owasp.get("vectors", []):
            docs.append(
                Document(
                    id=v["id"],
                    kind="owasp_vector",
                    title=v.get("title", v["id"]),
                    tags=v.get("tags", []),
                    owasp=v["id"],
                    text=f"{v.get('title', '')} {v.get('summary', '')} {v.get('test', '')}",
                    body=v.get("remediation", ""),
                    applies_to=v.get("tags", []),
                    meta={"summary": v.get("summary", ""), "remediation": v.get("remediation", "")},
                )
            )
    return docs


class RagStore:
    """TF-IDF cosine retriever over the Frida + OWASP corpus."""

    def __init__(self, documents: list[Document] | None = None):
        self.documents = documents if documents is not None else load_documents()
        if not self.documents:
            raise RuntimeError("RAG store is empty: no Frida templates or OWASP vectors found.")
        self._doc_tokens = [d._tokens() for d in self.documents]
        self._df: Counter[str] = Counter()
        for toks in self._doc_tokens:
            self._df.update(set(toks))
        self._n = len(self.documents)
        self._doc_vecs = [self._vectorize(toks) for toks in self._doc_tokens]

    def _idf(self, term: str) -> float:
        return math.log((self._n + 1) / (self._df.get(term, 0) + 1)) + 1.0

    def _vectorize(self, tokens: list[str]) -> dict[str, float]:
        tf = Counter(tokens)
        vec = {t: (c / len(tokens)) * self._idf(t) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {t: v / norm for t, v in vec.items()}

    @staticmethod
    def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
        if len(a) > len(b):
            a, b = b, a
        return sum(v * b.get(t, 0.0) for t, v in a.items())

    def retrieve(
        self,
        query: str | list[str],
        k: int = 4,
        kinds: tuple[str, ...] | None = None,
    ) -> list[tuple[Document, float]]:
        """Return up to k (document, score) pairs ranked by relevance to the query.

        `query` may be free text or a list of tags (e.g. a PTG node's rag_tags).
        `kinds` optionally filters to {"frida_template"} or {"owasp_vector"}.
        """
        if isinstance(query, list):
            query = " ".join(query)
        qvec = self._vectorize(_tokenize(query) or ["_"])
        scored = []
        for doc, dvec in zip(self.documents, self._doc_vecs):
            if kinds and doc.kind not in kinds:
                continue
            scored.append((doc, self._cosine(qvec, dvec)))
        scored.sort(key=lambda x: x[1], reverse=True)
        return [pair for pair in scored[:k] if pair[1] > 0.0]

    def frida_templates(self) -> list[Document]:
        return [d for d in self.documents if d.kind == "frida_template"]

    def owasp_vectors(self) -> list[Document]:
        return [d for d in self.documents if d.kind == "owasp_vector"]

    def stats(self) -> dict[str, int]:
        return {
            "documents": len(self.documents),
            "frida_templates": len(self.frida_templates()),
            "owasp_vectors": len(self.owasp_vectors()),
        }


if __name__ == "__main__":
    store = RagStore()
    print("RAG store:", store.stats())
    for q in ["ssl pinning bypass", ["insecure_storage", "sharedpreferences"], "weak_crypto aes ecb"]:
        print(f"\nquery: {q}")
        for doc, score in store.retrieve(q, k=3):
            print(f"  {score:.3f}  [{doc.kind}] {doc.id} - {doc.title}")
