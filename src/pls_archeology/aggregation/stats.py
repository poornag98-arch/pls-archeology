"""Compute executive-summary statistics from inventory + graph + analysis run."""

from __future__ import annotations

import networkx as nx

from pls_archeology.analysis.models import AnalysisRun
from pls_archeology.graph.builder import TABLE_NODE, PLSQL_NODE
from pls_archeology.graph.queries import callers_of
from pls_archeology.parser.models import ObjectInventory


def compute(
    inventory: ObjectInventory,
    G: nx.MultiDiGraph,
    run: AnalysisRun,
) -> dict:
    # Object counts by type
    type_counts: dict[str, int] = {}
    for obj in inventory.objects:
        type_counts[obj.object_type.value] = type_counts.get(obj.object_type.value, 0) + 1

    # Unique tables
    all_tables = {
        G.nodes[n]["name"]
        for n, d in G.nodes(data=True)
        if d.get("node_type") == TABLE_NODE
    }

    # Fan-in: how many PL/SQL objects call each node
    fan_in: dict[str, int] = {}
    for node, data in G.nodes(data=True):
        if data.get("node_type") != PLSQL_NODE:
            continue
        count = len(callers_of(G, node))
        if count:
            label = data.get("parent_package") and f"{data['parent_package']}.{data['name']}" or data.get("name", node)
            fan_in[label] = count
    top_fan_in = sorted(fan_in.items(), key=lambda x: -x[1])[:5]

    # Oracle construct totals
    construct_counts: dict[str, int] = {}
    for obj in inventory.objects:
        for flag in obj.oracle_flags:
            construct_counts[flag] = construct_counts.get(flag, 0) + 1

    # LLM analysis totals
    total_risks = sum(len(a.migration_risk_flags) for a in run.results.values())
    total_hallucinations = sum(len(a.hallucinated_tables) for a in run.results.values())
    hallucinated_details: list[dict] = [
        {"object": key, "tables": a.hallucinated_tables}
        for key, a in run.results.items()
        if a.hallucinated_tables
    ]

    return {
        "type_counts": type_counts,
        "total_objects": len(inventory.objects),
        "analyzed_objects": len(run.results),
        "error_objects": len(run.errors),
        "total_tables": len(all_tables),
        "table_names": sorted(all_tables),
        "top_fan_in": top_fan_in,
        "construct_counts": construct_counts,
        "total_risks": total_risks,
        "total_hallucinations": total_hallucinations,
        "hallucinated_details": hallucinated_details,
        "model_used": run.model_used,
        "analyzed_at": run.analyzed_at.strftime("%Y-%m-%d %H:%M UTC"),
    }
