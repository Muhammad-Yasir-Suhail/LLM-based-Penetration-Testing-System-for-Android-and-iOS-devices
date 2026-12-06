"""Load a corpus of REAL, correct Frida scripts for the repair task.

Sources (all real, cited in CITATIONS.md):
  * the project's own 16 verified Frida templates (``rag/frida_templates/*.js``), grounded
    in OWASP MASTG / Frida techniques - always available, no download;
  * optional local clones of permissively-licensed corpora you add yourself:
      - 0xdea/frida-scripts        (MIT)
      - zengfr/frida-codeshare-scripts (Apache-2.0)

These correct scripts are the targets that the fault-injection engine mutates into
(broken, error) pairs. stdlib only; reads local files, downloads nothing.
"""

from __future__ import annotations

import os
from typing import Any

from member2.rag.store import RagStore


def load_templates(store: RagStore | None = None) -> list[dict[str, str]]:
    """The 16 verified in-repo Frida templates as corpus scripts."""
    store = store or RagStore()
    out: list[dict[str, str]] = []
    for d in store.frida_templates():
        out.append({"id": d.id, "code": d.body.strip(), "source": "member2_verified_templates (OWASP MASTG / Frida)"})
    return out


def load_dir(root: str, source_label: str, max_bytes: int = 20000) -> list[dict[str, str]]:
    """Load every ``.js`` under ``root`` as a corpus script.

    ``source_label`` is recorded as provenance (e.g. "0xdea/frida-scripts (MIT)"). The
    ``__author`` suffix used by some corpora is preserved in the id for attribution.
    """
    out: list[dict[str, str]] = []
    if not os.path.isdir(root):
        return out
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            if not name.endswith(".js"):
                continue
            path = os.path.join(dirpath, name)
            try:
                if os.path.getsize(path) > max_bytes:
                    continue
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    code = f.read().strip()
            except OSError:
                continue
            if not code:
                continue
            rel = os.path.relpath(path, root).replace("\\", "/")
            out.append({"id": rel, "code": code, "source": source_label})
    return out


def load_corpus(owapp_free_dirs: list[tuple[str, str]] | None = None,
                include_templates: bool = True) -> list[dict[str, str]]:
    """Combine the in-repo templates with any local corpora dirs [(path, label), ...]."""
    scripts: list[dict[str, str]] = []
    if include_templates:
        scripts += load_templates()
    for path, label in (owapp_free_dirs or []):
        scripts += load_dir(path, label)
    # de-duplicate by code
    seen: set[str] = set()
    uniq: list[dict[str, str]] = []
    for s in scripts:
        key = s["code"]
        if key not in seen:
            seen.add(key)
            uniq.append(s)
    return uniq


if __name__ == "__main__":
    import json
    c = load_templates()
    print(f"templates: {len(c)}")
    print("ids:", json.dumps([s["id"] for s in c]))
