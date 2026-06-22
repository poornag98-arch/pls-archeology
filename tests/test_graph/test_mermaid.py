"""Tests for Mermaid export correctness and syntax validity."""

import pytest
from pls_archeology.parser.extractor import extract_inventory
from pls_archeology.graph.builder import build_graph
from pls_archeology.graph.mermaid import export_call_graph, export_table_graph


@pytest.fixture(scope="module")
def graph(fixtures_dir):
    return build_graph(extract_inventory(fixtures_dir))


@pytest.fixture(scope="module")
def call_diagram(graph):
    return export_call_graph(graph)


@pytest.fixture(scope="module")
def table_diagram(graph):
    return export_table_graph(graph)


# ── call graph ───────────────────────────────────────────────────────────────

def test_call_graph_starts_with_flowchart(call_diagram):
    assert call_diagram.startswith("flowchart TD")


def test_call_graph_contains_archive_node(call_diagram):
    assert "ARCHIVE_OLD_ORDERS" in call_diagram


def test_call_graph_contains_trigger_node(call_diagram):
    assert "TRG_ORDERS_AUDIT" in call_diagram


def test_call_graph_contains_call_arrow(call_diagram):
    assert "-->" in call_diagram


def test_call_graph_has_fulfill_to_archive_edge(call_diagram):
    # The edge line should contain both nodes and an arrow
    lines = call_diagram.splitlines()
    edge_lines = [l for l in lines if "-->" in l]
    found = any("FULFILL_ORDER" in l and "ARCHIVE_OLD_ORDERS" in l for l in edge_lines)
    assert found, f"fulfill→archive edge not found in:\n{call_diagram}"


def test_call_graph_no_table_nodes(call_diagram):
    # Table nodes should not appear in the call graph
    assert "TABLE_" not in call_diagram


# ── table graph ───────────────────────────────────────────────────────────────

def test_table_graph_starts_with_flowchart(table_diagram):
    assert table_diagram.startswith("flowchart LR")


def test_table_graph_contains_orders_table(table_diagram):
    assert "ORDERS" in table_diagram


def test_table_graph_contains_audit_log(table_diagram):
    assert "AUDIT_LOG" in table_diagram


def test_table_graph_reads_edges(table_diagram):
    assert "--reads-->" in table_diagram


def test_table_graph_writes_edges(table_diagram):
    assert "--writes-->" in table_diagram


def test_table_graph_no_plsql_call_arrows(table_diagram):
    # Pure call arrows (-->) without a label should not appear
    lines = table_diagram.splitlines()
    bare_arrows = [l for l in lines if " --> " in l and "--reads-->" not in l and "--writes-->" not in l]
    assert bare_arrows == [], f"unexpected bare arrows: {bare_arrows}"


# ── node ID safety ────────────────────────────────────────────────────────────

def test_no_dots_in_node_ids(call_diagram):
    lines = call_diagram.splitlines()
    node_def_lines = [l for l in lines if '("' in l or "([" in l or "[[" in l or ">\"" in l]
    for line in node_def_lines:
        node_id = line.strip().split("(")[0].split("[")[0].split(">")[0].strip()
        assert "." not in node_id, f"dot in node ID: {node_id!r}"
