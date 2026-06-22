"""
Build a networkx DiGraph from an ObjectInventory.

Node types:
  plsql_object  — a PL/SQL procedure, function, package, trigger, etc.
  table         — a database table or view referenced by DML

Edge relations (stored in edge attr "relation"):
  calls   — one PL/SQL object calls another
  reads   — object reads from a table
  writes  — object writes to a table
"""

from __future__ import annotations

import networkx as nx

from pls_archeology.parser.models import ObjectInventory, ObjectType, PlsqlObject, TableAccess

PLSQL_NODE = "plsql_object"
TABLE_NODE = "table"

REL_CALLS = "calls"
REL_READS = "reads"
REL_WRITES = "writes"


def obj_node_id(obj: PlsqlObject) -> str:
    """Stable, unique node ID for a PL/SQL object."""
    if obj.parent_package:
        return f"{obj.parent_package}.{obj.name}".upper()
    if obj.object_type == ObjectType.PACKAGE_BODY:
        return f"{obj.name}__BODY".upper()
    return obj.name.upper()


def table_node_id(table_name: str) -> str:
    return f"TABLE:{table_name.upper()}"


def _resolve_callee(G: nx.MultiDiGraph, callee_name: str, callee_package: str | None) -> str:
    """
    Try to link an unqualified callee name to an existing graph node.
    Falls back to the bare uppercase name (creates an 'unknown' node).
    """
    if callee_package:
        qualified = f"{callee_package}.{callee_name}".upper()
        if qualified in G:
            return qualified

    exact = callee_name.upper()
    if exact in G:
        return exact

    # Unqualified intra-package call: scan for a node whose suffix matches
    for node in G.nodes:
        if "." in node and node.split(".")[-1] == exact:
            return node

    return exact


def build_graph(inventory: ObjectInventory) -> nx.MultiDiGraph:
    """
    Returns a MultiDiGraph so that a single (object, table) pair can carry
    both a 'reads' and a 'writes' edge when the access type is READ_WRITE.
    """
    G: nx.MultiDiGraph = nx.MultiDiGraph()

    # Pass 1 — object nodes
    for obj in inventory.objects:
        nid = obj_node_id(obj)
        G.add_node(
            nid,
            node_type=PLSQL_NODE,
            object_type=obj.object_type.value,
            name=obj.name,
            parent_package=obj.parent_package,
            oracle_flags=list(obj.oracle_flags),
            file_path=obj.location.file_path,
            extraction_confidence=obj.extraction_confidence.value,
        )

    # Pass 2 — edges (all nodes present now, so callee resolution works)
    for obj in inventory.objects:
        src = obj_node_id(obj)

        for edge in obj.call_edges:
            target = _resolve_callee(G, edge.callee_name, edge.callee_package)
            if target not in G:
                G.add_node(
                    target,
                    node_type=PLSQL_NODE,
                    object_type="unknown",
                    name=edge.callee_name,
                    parent_package=edge.callee_package,
                    oracle_flags=[],
                    file_path="",
                    extraction_confidence="heuristic",
                )
            G.add_edge(src, target, relation=REL_CALLS, confidence=edge.confidence.value)

        for ref in obj.table_refs:
            tid = table_node_id(ref.table_name)
            if tid not in G:
                G.add_node(tid, node_type=TABLE_NODE, name=ref.table_name)
            if ref.access in (TableAccess.READ, TableAccess.READ_WRITE):
                G.add_edge(src, tid, relation=REL_READS, confidence=ref.confidence.value)
            if ref.access in (TableAccess.WRITE, TableAccess.READ_WRITE):
                G.add_edge(src, tid, relation=REL_WRITES, confidence=ref.confidence.value)

    return G
