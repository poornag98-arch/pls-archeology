"""Assemble the per-object analysis prompt from inventory + knowledge graph."""

from __future__ import annotations

import warnings
import networkx as nx

from pls_archeology.graph.builder import obj_node_id
from pls_archeology.graph.queries import callees_of
from pls_archeology.parser.models import ObjectInventory, PlsqlObject

MAX_SOURCE_CHARS = 20_000

SYSTEM_PROMPT = (
    "You are an expert Oracle PL/SQL analyst helping migrate a legacy codebase to PostgreSQL. "
    "Use the analyze_plsql_object tool to return structured documentation for the object below. "
    "Base every claim ONLY on the source code and static-analysis context provided — do not invent "
    "table names, procedure names, or behaviours that are not present in the source."
)


def _fmt_params(obj: PlsqlObject) -> str:
    if not obj.parameters:
        return "none"
    parts = [f"{p.name} {p.direction.value} {p.data_type}" for p in obj.parameters]
    if obj.return_type:
        parts.append(f"RETURN {obj.return_type}")
    return ",  ".join(parts)


def _fmt_tables(obj: PlsqlObject) -> str:
    if not obj.table_refs:
        return "none"
    reads  = [r.table_name for r in obj.table_refs if r.access.value in ("read", "read_write")]
    writes = [r.table_name for r in obj.table_refs if r.access.value in ("write", "read_write")]
    lines = []
    if reads:
        lines.append(f"Read:  {', '.join(sorted(set(reads)))}")
    if writes:
        lines.append(f"Write: {', '.join(sorted(set(writes)))}")
    return "\n".join(lines) or "none"


def _obj_index(inventory: ObjectInventory) -> dict[str, PlsqlObject]:
    """Map graph node ID → PlsqlObject."""
    return {obj_node_id(o): o for o in inventory.objects}


def assemble_prompt(
    obj: PlsqlObject,
    inventory: ObjectInventory,
    G: nx.MultiDiGraph,
) -> tuple[str, str]:
    """Return (system, user) prompt strings for a single PlsqlObject."""
    node = obj_node_id(obj)
    callee_ids = callees_of(G, node)

    idx = _obj_index(inventory)
    callee_lines: list[str] = []
    for cid in callee_ids:
        callee = idx.get(cid)
        if callee:
            callee_lines.append(f"  {callee.name}({_fmt_params(callee)})")

    label = f"{obj.parent_package}.{obj.name}" if obj.parent_package else obj.name
    header = (
        f"OBJECT: {label} ({obj.object_type.value.upper()})\n"
        f"FILE:   {obj.location.file_path}\n"
    )
    static_section = (
        "─── STATIC ANALYSIS ────────────────────────────────────────────\n"
        f"Parameters:        {_fmt_params(obj)}\n"
        f"Tables:\n{_fmt_tables(obj)}\n"
        f"Oracle constructs: {', '.join(obj.oracle_flags) or 'none'}"
    )
    dep_section = ""
    if callee_lines:
        dep_section = (
            "\n─── RESOLVED DEPENDENCIES (callee signatures) ──────────────────\n"
            + "\n".join(callee_lines)
        )

    budget = MAX_SOURCE_CHARS - len(header) - len(static_section) - len(dep_section) - 300
    raw = obj.raw_source
    if len(raw) > budget:
        warnings.warn(
            f"{label}: source truncated {len(raw)}→{budget} chars "
            "(chunking is a known future improvement)",
            stacklevel=2,
        )
        raw = raw[:budget] + "\n[… TRUNCATED …]"

    user = (
        header
        + "─── SOURCE ─────────────────────────────────────────────────────\n"
        + raw
        + "\n\n"
        + static_section
        + dep_section
    )
    return SYSTEM_PROMPT, user
