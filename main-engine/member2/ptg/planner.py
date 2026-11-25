"""Penetration Task Graph (PTG) planner.

Step 4 of Member 2 (feature/finetune-ptg-eval).

Converts a static ``app_schema.json`` (Member 1's output) into a Directed Acyclic
Graph of pentest tasks using NetworkX. Edges encode strict causal preconditions so a
downstream LLM/agent executes steps in a legal order and cannot loop:

    Recon -> SSL Unhooking -> API Interception -> Business Logic Exploitation

The planner is deterministic and offline: no emulator, proxy, or model call. It is the
only place the execution order is decided, which is what keeps the dynamic members from
hallucinating an out-of-order plan.

Output conforms to ``interfaces/ptg_graph.contract.json``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import networkx as nx

SCHEMA_VERSION = "1.0"

# Canonical phase order. A task may only depend on tasks in an earlier-or-equal phase,
# and every non-recon task ultimately descends from the single recon root.
PHASES = [
    "recon",
    "ssl_unhooking",
    "api_interception",
    "content_provider",
    "business_logic",
    "exploitation",
]
PHASE_INDEX = {p: i for i, p in enumerate(PHASES)}


@dataclass
class TaskNode:
    """One pentest task in the graph."""

    id: str
    phase: str
    task: str
    title: str
    technique: str
    owasp_masvs: str
    priority: int
    produces: list[str] = field(default_factory=list)
    requires: list[str] = field(default_factory=list)  # capability names
    preconditions: list[str] = field(default_factory=list)  # resolved node ids
    target: dict[str, Any] = field(default_factory=dict)
    rag_tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "phase": self.phase,
            "task": self.task,
            "title": self.title,
            "technique": self.technique,
            "owasp_masvs": self.owasp_masvs,
            "priority": self.priority,
            "preconditions": self.preconditions,
            "produces": self.produces,
            "target": self.target,
            "rag_tags": self.rag_tags,
        }


class PTGPlanner:
    """Builds a Penetration Task Graph from an ``app_schema`` dict."""

    def __init__(self, app_schema: dict[str, Any]):
        if not isinstance(app_schema, dict):
            raise TypeError("app_schema must be a dict parsed from app_schema.json")
        self.schema = app_schema
        self.findings = app_schema.get("findings", {}) or {}
        self.nodes: list[TaskNode] = []
        self._counters: dict[str, int] = {}
        self.graph: nx.DiGraph | None = None

    # -- node id helpers ----------------------------------------------------
    def _next_id(self, prefix: str) -> str:
        self._counters[prefix] = self._counters.get(prefix, 0) + 1
        return f"T-{prefix}-{self._counters[prefix]:02d}"

    def _add(self, node: TaskNode) -> TaskNode:
        self.nodes.append(node)
        return node

    # -- task generation ----------------------------------------------------
    def _recon_root(self) -> TaskNode:
        pkg = self.schema.get("app", {}).get("package_name", "unknown")
        return self._add(
            TaskNode(
                id="T-RECON-00",
                phase="recon",
                task="static_recon",
                title=f"Static reconnaissance of {pkg}",
                technique="ast_schema_review",
                owasp_masvs="MASVS-CODE-1",
                priority=1,
                produces=["attack_surface", "adb_shell"],
                requires=[],
                rag_tags=["recon", "attack_surface"],
                target={
                    "package": pkg,
                    "exported_components": len(self.schema.get("exported_components", [])),
                    "permissions": len(self.schema.get("permissions", [])),
                },
            )
        )

    def _generate_tasks(self) -> None:
        self._recon_root()

        # Root detection -> Frida root bypass. Produces a usable instrumentation session.
        for rd in self.findings.get("root_detection", []) or []:
            self._add(
                TaskNode(
                    id=self._next_id("ROOT"),
                    phase="ssl_unhooking",
                    task="root_bypass",
                    title=f"Bypass root detection in {rd.get('class', '')}",
                    technique="frida_root_bypass",
                    owasp_masvs="MASVS-RESILIENCE-1",
                    priority=2,
                    produces=["runtime_instrumentation"],
                    requires=["attack_surface"],
                    rag_tags=["root_detection", "frida", "resilience"],
                    target={"class": rd.get("class"), "method": rd.get("method"), "evidence": rd.get("evidence")},
                )
            )

        # Insecure SSL TrustManager / pinning -> SSL unhook. Produces decrypted traffic.
        for ssl in self.findings.get("ssl_trustmanagers", []) or []:
            if not ssl.get("insecure", True):
                continue
            self._add(
                TaskNode(
                    id=self._next_id("SSL"),
                    phase="ssl_unhooking",
                    task="ssl_unhook",
                    title=f"Unhook SSL validation in {ssl.get('class', '')}",
                    technique="frida_ssl_bypass",
                    owasp_masvs="MASVS-NETWORK-1",
                    priority=2,
                    produces=["decrypted_traffic", "runtime_instrumentation"],
                    requires=["attack_surface"],
                    rag_tags=["ssl_pinning", "frida", "network"],
                    target={"class": ssl.get("class"), "method": ssl.get("method"), "evidence": ssl.get("evidence")},
                )
            )

        # Network endpoints / exported surface -> API interception. Needs decrypted traffic
        # when the app uses HTTPS; cleartext endpoints can be read straight after recon.
        has_https = bool([s for s in self.findings.get("ssl_trustmanagers", []) or [] if s.get("insecure", True)])
        cleartext = self.findings.get("cleartext_endpoints", []) or []
        if has_https or cleartext:
            self._add(
                TaskNode(
                    id=self._next_id("API"),
                    phase="api_interception",
                    task="api_interception",
                    title="Intercept and map REST/GraphQL API traffic",
                    technique="mitmproxy_capture",
                    owasp_masvs="MASVS-NETWORK-2",
                    priority=3,
                    produces=["intercepted_api"],
                    requires=["decrypted_traffic"] if has_https else ["attack_surface"],
                    rag_tags=["api", "mitmproxy", "network"],
                    target={"cleartext_endpoints": [c.get("url") for c in cleartext]},
                )
            )
            # API tampering (IDOR/BOLA) once traffic is visible.
            self._add(
                TaskNode(
                    id=self._next_id("IDOR"),
                    phase="api_interception",
                    task="api_tampering",
                    title="Test API parameters for IDOR / BOLA / privilege escalation",
                    technique="parameter_tampering",
                    owasp_masvs="MASVS-AUTH-2",
                    priority=4,
                    produces=["authz_findings"],
                    requires=["intercepted_api"],
                    rag_tags=["idor", "bola", "authz"],
                    target={},
                )
            )

        # Exported Content Providers -> SQLi fuzzing via adb shell (no SSL dependency).
        for cp in self.schema.get("content_providers", []) or []:
            if not cp.get("exported", False):
                continue
            self._add(
                TaskNode(
                    id=self._next_id("CP"),
                    phase="content_provider",
                    task="content_provider_sqli",
                    title=f"Fuzz exported content provider {cp.get('authority', '')}",
                    technique="adb_content_sqli",
                    owasp_masvs="MASVS-PLATFORM-2",
                    priority=4,
                    produces=["provider_findings"],
                    requires=["adb_shell"],
                    rag_tags=["content_provider", "sqli", "platform"],
                    target={"authority": cp.get("authority"), "uris": cp.get("uris", [])},
                )
            )

        # WebView @JavascriptInterface -> client-side RCE / bridge abuse.
        for js in self.findings.get("javascript_interfaces", []) or []:
            self._add(
                TaskNode(
                    id=self._next_id("WEBV"),
                    phase="exploitation",
                    task="webview_bridge_abuse",
                    title=f"Abuse @JavascriptInterface '{js.get('interface_name', '')}' in {js.get('class', '')}",
                    technique="webview_js_bridge",
                    owasp_masvs="MASVS-PLATFORM-2",
                    priority=5,
                    produces=["client_rce"],
                    requires=["runtime_instrumentation"],
                    rag_tags=["webview", "javascriptinterface", "platform"],
                    target={"class": js.get("class"), "interface": js.get("interface_name")},
                )
            )

        # Hardcoded secrets / weak crypto / insecure storage -> local data exposure.
        secrets = self.findings.get("hardcoded_secrets", []) or []
        crypto = self.findings.get("crypto_misuse", []) or []
        storage = self.findings.get("sensitive_storage", []) or []
        if secrets or crypto or storage:
            self._add(
                TaskNode(
                    id=self._next_id("DATA"),
                    phase="exploitation",
                    task="local_data_exposure",
                    title="Extract hardcoded secrets, break weak crypto, dump insecure storage",
                    technique="static_plus_runtime_extraction",
                    owasp_masvs="MASVS-STORAGE-1",
                    priority=5,
                    produces=["secret_material"],
                    requires=["attack_surface"],
                    rag_tags=["hardcoded_secret", "weak_crypto", "insecure_storage", "storage"],
                    target={
                        "hardcoded_secrets": [s.get("name") for s in secrets],
                        "crypto": [f"{c.get('algorithm')}/{c.get('mode')}" for c in crypto],
                        "storage": [f"{s.get('store')}:{s.get('class')}" for s in storage],
                    },
                )
            )

        # Business logic exploitation -> depends on seeing the API. Always worth planning
        # when there is an interceptable API; the invariant engine (FYP-2) consumes it.
        if has_https or cleartext:
            self._add(
                TaskNode(
                    id=self._next_id("BIZ"),
                    phase="business_logic",
                    task="business_logic_invariants",
                    title="Infer business-logic invariants and synthesise violating payloads",
                    technique="semantic_invariant_fuzzing",
                    owasp_masvs="MASVS-AUTH-3",
                    priority=6,
                    produces=["logic_findings"],
                    requires=["intercepted_api"],
                    rag_tags=["business_logic", "invariant", "authz"],
                    target={},
                )
            )

    # -- graph assembly -----------------------------------------------------
    def _resolve_edges(self) -> None:
        """Wire each task's `requires` capabilities to the nodes that `produce` them.

        If a required capability has no producer (e.g. no SSL finding), the task falls
        back to the recon root so every node stays reachable and the graph stays connected.
        """
        producers: dict[str, list[TaskNode]] = {}
        for n in self.nodes:
            for cap in n.produces:
                producers.setdefault(cap, []).append(n)

        recon = self.nodes[0]
        for n in self.nodes:
            if n.id == recon.id:
                continue
            resolved: list[str] = []
            for cap in n.requires:
                for prod in producers.get(cap, []):
                    if prod.id != n.id and PHASE_INDEX[prod.phase] <= PHASE_INDEX[n.phase]:
                        resolved.append(prod.id)
            if not resolved:
                resolved = [recon.id]
            # de-duplicate, keep order
            n.preconditions = list(dict.fromkeys(resolved))

    def build(self) -> nx.DiGraph:
        self._generate_tasks()
        self._resolve_edges()

        g = nx.DiGraph()
        for n in self.nodes:
            g.add_node(n.id, **n.to_dict())
        for n in self.nodes:
            for pre in n.preconditions:
                g.add_edge(pre, n.id, type="precondition")

        if not nx.is_directed_acyclic_graph(g):
            cycle = nx.find_cycle(g)
            raise ValueError(f"PTG is not a DAG; causal cycle detected: {cycle}")
        self.graph = g
        return g

    # -- export -------------------------------------------------------------
    def to_ptg_dict(self) -> dict[str, Any]:
        if self.graph is None:
            self.build()
        g = self.graph
        topo = list(nx.topological_sort(g))
        phase_counts: dict[str, int] = {}
        for n in self.nodes:
            phase_counts[n.phase] = phase_counts.get(n.phase, 0) + 1
        return {
            "schema_version": SCHEMA_VERSION,
            "app_package": self.schema.get("app", {}).get("package_name", "unknown"),
            "source_apk_sha256": self.schema.get("app", {}).get("apk_sha256"),
            "phases": PHASES,
            "is_dag": True,
            "nodes": [g.nodes[nid] for nid in topo],
            "edges": [{"from": u, "to": v, "type": "precondition"} for u, v in g.edges()],
            "topological_order": topo,
            "stats": {
                "node_count": g.number_of_nodes(),
                "edge_count": g.number_of_edges(),
                "phase_counts": phase_counts,
            },
        }


def plan(app_schema: dict[str, Any]) -> dict[str, Any]:
    """Convenience: schema dict -> ptg_graph dict."""
    return PTGPlanner(app_schema).to_ptg_dict()


def plan_file(app_schema_path: str, out_path: str | None = None) -> dict[str, Any]:
    """Read an app_schema.json file, build the PTG, optionally write ptg_graph.json."""
    with open(app_schema_path, "r", encoding="utf-8") as f:
        schema = json.load(f)
    ptg = plan(schema)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(ptg, f, indent=2)
    return ptg


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Build a Penetration Task Graph from app_schema.json")
    ap.add_argument("app_schema", help="path to app_schema.json")
    ap.add_argument("-o", "--out", default="ptg_graph.json", help="output path for ptg_graph.json")
    args = ap.parse_args()
    result = plan_file(args.app_schema, args.out)
    print(
        f"PTG built: {result['stats']['node_count']} tasks, {result['stats']['edge_count']} edges -> {args.out}"
    )
