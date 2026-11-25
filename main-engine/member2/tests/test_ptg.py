"""Tests for the PTG planner (Step 4): DAG validity and causal ordering."""

import json
import os

import networkx as nx
import pytest

from member2.ptg.planner import PHASE_INDEX, PTGPlanner, plan

SAMPLES = os.path.join(os.path.dirname(__file__), "..", "interfaces", "samples")


def _load(name):
    with open(os.path.join(SAMPLES, name), "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.mark.parametrize("sample", ["insecurebankv2.app_schema.json", "androgoat.app_schema.json"])
def test_graph_is_a_dag(sample):
    g = PTGPlanner(_load(sample)).build()
    assert nx.is_directed_acyclic_graph(g)


def test_recon_root_has_no_preconditions():
    ptg = plan(_load("insecurebankv2.app_schema.json"))
    recon = next(n for n in ptg["nodes"] if n["id"] == "T-RECON-00")
    assert recon["preconditions"] == []
    assert recon["phase"] == "recon"


def test_every_nonroot_node_descends_from_recon():
    schema = _load("insecurebankv2.app_schema.json")
    g = PTGPlanner(schema).build()
    for node in g.nodes:
        if node == "T-RECON-00":
            continue
        assert nx.has_path(g, "T-RECON-00", node), f"{node} is not reachable from recon root"


def test_causal_order_ssl_before_api():
    """The spec's chain: Recon -> SSL Unhooking -> API Interception -> Business Logic."""
    schema = _load("insecurebankv2.app_schema.json")
    g = PTGPlanner(schema).build()
    ssl = [n for n, d in g.nodes(data=True) if d["task"] == "ssl_unhook"]
    api = [n for n, d in g.nodes(data=True) if d["task"] == "api_interception"]
    assert ssl and api
    for a in api:
        # at least one SSL node must be an ancestor of the API node
        assert any(nx.has_path(g, s, a) for s in ssl)


def test_business_logic_after_api():
    g = PTGPlanner(_load("insecurebankv2.app_schema.json")).build()
    api = [n for n, d in g.nodes(data=True) if d["task"] == "api_interception"]
    biz = [n for n, d in g.nodes(data=True) if d["task"] == "business_logic_invariants"]
    assert biz
    for b in biz:
        assert any(nx.has_path(g, a, b) for a in api)


def test_edges_never_go_backwards_in_phase():
    g = PTGPlanner(_load("androgoat.app_schema.json")).build()
    for u, v in g.edges():
        assert PHASE_INDEX[g.nodes[u]["phase"]] <= PHASE_INDEX[g.nodes[v]["phase"]]


def test_topological_order_is_consistent():
    ptg = plan(_load("androgoat.app_schema.json"))
    order = {nid: i for i, nid in enumerate(ptg["topological_order"])}
    for e in ptg["edges"]:
        assert order[e["from"]] < order[e["to"]]


def test_content_provider_task_only_for_exported_providers():
    ptg = plan(_load("insecurebankv2.app_schema.json"))
    cp_nodes = [n for n in ptg["nodes"] if n["task"] == "content_provider_sqli"]
    # InsecureBankv2 sample has one exported provider
    assert len(cp_nodes) == 1
    assert cp_nodes[0]["preconditions"] == ["T-RECON-00"]  # needs only adb shell, not SSL


def test_stats_match_graph():
    ptg = plan(_load("androgoat.app_schema.json"))
    assert ptg["stats"]["node_count"] == len(ptg["nodes"])
    assert ptg["stats"]["edge_count"] == len(ptg["edges"])
    assert ptg["is_dag"] is True


def test_rejects_non_dict():
    with pytest.raises(TypeError):
        PTGPlanner(["not", "a", "schema"])
