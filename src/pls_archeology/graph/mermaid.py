"""
Mermaid diagram exporters.

export_call_graph()  → flowchart TD  (object → object via call edges)
export_table_graph() → flowchart LR  (object → table via read/write edges)
"""

from __future__ import annotations

import networkx as nx

from .builder import PLSQL_NODE, TABLE_NODE, REL_CALLS, REL_READS, REL_WRITES


def _safe_id(node: str) -> str:
    """Mermaid node IDs must be alphanumeric + underscore."""
    return node.replace(".", "_").replace(":", "_").replace(" ", "_").replace("-", "_")


def _node_label(node: str, data: dict) -> str:
    label = data.get("name", node)
    pkg = data.get("parent_package")
    if pkg:
        label = f"{pkg}.{label}"
    return label


def _obj_shape(data: dict) -> tuple[str, str]:
    """(open_bracket, close_bracket) shapes by object type."""
    t = data.get("object_type", "")
    if t == "function":
        return "([", "])"
    if t in ("package", "package_body"):
        return "[[", "]]"
    if t == "trigger":
        return ">", "]"
    return "(", ")"   # procedure / unknown


def export_call_graph(G: nx.DiGraph, title: str = "") -> str:
    lines = ["flowchart TD"]
    if title:
        lines.append(f"    %% {title}")

    # Include every plsql_object node
    obj_nodes = {n for n, d in G.nodes(data=True) if d.get("node_type") == PLSQL_NODE}

    for node in sorted(obj_nodes):
        data = G.nodes[node]
        nid = _safe_id(node)
        label = _node_label(node, data)
        o, c = _obj_shape(data)
        lines.append(f'    {nid}{o}"{label}"{c}')

    for u, v, d in G.edges(data=True):
        if d.get("relation") == REL_CALLS and u in obj_nodes and v in obj_nodes:
            lines.append(f"    {_safe_id(u)} --> {_safe_id(v)}")

    return "\n".join(lines)


def export_table_graph(G: nx.DiGraph, title: str = "") -> str:
    lines = ["flowchart LR"]
    if title:
        lines.append(f"    %% {title}")

    obj_nodes: set[str] = set()
    tbl_nodes: set[str] = set()
    edges: list[tuple[str, str, str]] = []

    for u, v, d in G.edges(data=True):
        rel = d.get("relation")
        if rel == REL_READS:
            obj_nodes.add(u)
            tbl_nodes.add(v)
            edges.append((u, v, "reads"))
        elif rel == REL_WRITES:
            obj_nodes.add(u)
            tbl_nodes.add(v)
            edges.append((u, v, "writes"))

    for node in sorted(obj_nodes):
        data = G.nodes[node]
        nid = _safe_id(node)
        label = _node_label(node, data)
        o, c = _obj_shape(data)
        lines.append(f'    {nid}{o}"{label}"{c}')

    for node in sorted(tbl_nodes):
        data = G.nodes[node]
        nid = _safe_id(node)
        label = data.get("name", node)
        lines.append(f'    {nid}[("{label}")]')

    for u, v, label in edges:
        lines.append(f"    {_safe_id(u)} --{label}--> {_safe_id(v)}")

    return "\n".join(lines)
