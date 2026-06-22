"""
Read-only query helpers over the dependency DiGraph.

All functions accept case-insensitive object names and resolve qualified
(pkg.proc) or unqualified names automatically.
"""

from __future__ import annotations

import networkx as nx

from .builder import PLSQL_NODE, TABLE_NODE, REL_CALLS, REL_READS, REL_WRITES


def _resolve(G: nx.DiGraph, name: str) -> str | None:
    """Find the canonical node ID for name (case-insensitive, partial-match aware)."""
    upper = name.upper()
    if upper in G:
        return upper
    for node in G.nodes:
        if node == upper or ("." in node and node.split(".")[-1] == upper):
            return node
    return None


def callers_of(G: nx.DiGraph, obj_name: str) -> list[str]:
    """PL/SQL objects that directly call obj_name."""
    node = _resolve(G, obj_name)
    if node is None:
        return []
    return [
        pred for pred in G.predecessors(node)
        if G.edges[pred, node].get("relation") == REL_CALLS
    ]


def callees_of(G: nx.DiGraph, obj_name: str) -> list[str]:
    """PL/SQL objects that obj_name directly calls."""
    node = _resolve(G, obj_name)
    if node is None:
        return []
    return [
        succ for succ in G.successors(node)
        if G.edges[node, succ].get("relation") == REL_CALLS
        and G.nodes[succ].get("node_type") == PLSQL_NODE
    ]


def tables_touched_by(G: nx.DiGraph, obj_name: str) -> list[dict[str, str]]:
    """Tables (read or written) by obj_name, with relation label."""
    node = _resolve(G, obj_name)
    if node is None:
        return []
    results = []
    for succ in G.successors(node):
        if G.nodes[succ].get("node_type") != TABLE_NODE:
            continue
        rel = G.edges[node, succ].get("relation", "")
        results.append({"table": G.nodes[succ]["name"], "relation": rel})
    return results


def downstream_of(G: nx.DiGraph, obj_name: str) -> set[str]:
    """
    All PL/SQL objects reachable from obj_name via call edges
    (i.e. what breaks if obj_name changes its contract).
    """
    node = _resolve(G, obj_name)
    if node is None:
        return set()

    call_graph = nx.DiGraph(
        (u, v) for u, v, d in G.edges(data=True) if d.get("relation") == REL_CALLS
    )
    if node not in call_graph:
        return set()
    return {
        n for n in nx.descendants(call_graph, node)
        if G.nodes.get(n, {}).get("node_type") == PLSQL_NODE
    }


def upstream_of(G: nx.DiGraph, obj_name: str) -> set[str]:
    """All PL/SQL objects that transitively depend on (call) obj_name."""
    node = _resolve(G, obj_name)
    if node is None:
        return set()

    call_graph = nx.DiGraph(
        (u, v) for u, v, d in G.edges(data=True) if d.get("relation") == REL_CALLS
    )
    if node not in call_graph:
        return set()
    return nx.ancestors(call_graph, node)


def all_table_edges(G: nx.DiGraph) -> list[dict[str, str]]:
    """All object→table edges in the graph."""
    return [
        {
            "object": u,
            "table": G.nodes[v]["name"],
            "relation": d["relation"],
        }
        for u, v, d in G.edges(data=True)
        if d.get("relation") in (REL_READS, REL_WRITES)
    ]
