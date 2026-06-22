"""Tests for graph construction from the fixture inventory."""

import pytest
import networkx as nx
from pls_archeology.parser.extractor import extract_inventory
from pls_archeology.graph.builder import build_graph, PLSQL_NODE, TABLE_NODE, REL_CALLS, REL_READS, REL_WRITES


@pytest.fixture(scope="module")
def graph(fixtures_dir):
    inventory = extract_inventory(fixtures_dir)
    return build_graph(inventory)


def test_graph_is_directed(graph):
    assert isinstance(graph, nx.DiGraph)


def test_graph_has_plsql_nodes(graph):
    plsql = [n for n, d in graph.nodes(data=True) if d.get("node_type") == PLSQL_NODE]
    assert len(plsql) > 0


def test_graph_has_table_nodes(graph):
    tables = [n for n, d in graph.nodes(data=True) if d.get("node_type") == TABLE_NODE]
    assert len(tables) > 0


def test_archive_proc_node_exists(graph):
    assert "ARCHIVE_OLD_ORDERS" in graph.nodes


def test_trigger_node_exists(graph):
    assert "TRG_ORDERS_AUDIT" in graph.nodes


def test_fulfill_to_archive_call_edge_exists(graph):
    call_edges = [
        (u, v) for u, v, d in graph.edges(data=True)
        if d.get("relation") == REL_CALLS and v == "ARCHIVE_OLD_ORDERS"
    ]
    assert call_edges, "no CALLS edge pointing to ARCHIVE_OLD_ORDERS"


def test_table_nodes_have_name_attr(graph):
    for n, d in graph.nodes(data=True):
        if d.get("node_type") == TABLE_NODE:
            assert "name" in d


def test_reads_edges_present(graph):
    reads = [(u, v) for u, v, d in graph.edges(data=True) if d.get("relation") == REL_READS]
    assert reads, "no REL_READS edges in graph"


def test_writes_edges_present(graph):
    writes = [(u, v) for u, v, d in graph.edges(data=True) if d.get("relation") == REL_WRITES]
    assert writes, "no REL_WRITES edges in graph"


def test_orders_table_node_exists(graph):
    table_ids = [n for n, d in graph.nodes(data=True) if d.get("node_type") == TABLE_NODE]
    table_names = {graph.nodes[n]["name"].upper() for n in table_ids}
    assert "ORDERS" in table_names


def test_audit_log_table_node_exists(graph):
    table_ids = [n for n, d in graph.nodes(data=True) if d.get("node_type") == TABLE_NODE]
    table_names = {graph.nodes[n]["name"].upper() for n in table_ids}
    assert "AUDIT_LOG" in table_names
