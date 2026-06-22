"""Generate a Markdown report from inventory + graph + analysis run."""

from __future__ import annotations

import networkx as nx

from pls_archeology.analysis.models import AnalysisRun, ObjectAnalysis
from pls_archeology.graph.mermaid import export_call_graph, export_table_graph
from pls_archeology.parser.models import ObjectInventory, PlsqlObject
from .stats import compute


def _obj_section(obj: PlsqlObject, analysis: ObjectAnalysis | None) -> str:
    label = f"{obj.parent_package}.{obj.name}" if obj.parent_package else obj.name
    lines = [
        f"### `{label}` — {obj.object_type.value.upper()}",
        f"**File:** `{obj.location.file_path}` (lines {obj.location.start_line}–{obj.location.end_line})",
        "",
    ]

    if analysis:
        lines += [f"> {analysis.purpose}", ""]

    # Parameters (parser)
    if obj.parameters:
        lines.append("**Parameters** *(parser)*")
        for p in obj.parameters:
            default = f" = {p.default}" if p.default else ""
            lines.append(f"- `{p.name}` {p.direction.value} `{p.data_type}`{default}")
        if obj.return_type:
            lines.append(f"- **RETURN** `{obj.return_type}`")
        lines.append("")

    # Tables (parser)
    if obj.table_refs:
        lines.append("**Tables** *(parser)*")
        for ref in obj.table_refs:
            lines.append(f"- `{ref.table_name}` ({ref.access.value})")
        lines.append("")

    # Oracle flags (parser)
    if obj.oracle_flags:
        lines.append("**Oracle constructs** *(parser)*: " + ", ".join(f"`{f}`" for f in obj.oracle_flags))
        lines.append("")

    if analysis:
        if analysis.logic_summary:
            lines.append("**Logic** *(LLM)*")
            for step in analysis.logic_summary:
                lines.append(f"- {step}")
            lines.append("")

        if analysis.side_effects:
            lines.append("**Side effects** *(LLM)*: " + "; ".join(analysis.side_effects))
            lines.append("")

        if analysis.migration_risk_flags:
            lines.append("**⚠ Migration risks** *(LLM)*")
            for flag in analysis.migration_risk_flags:
                lines.append(f"- {flag}")
            lines.append("")

        if analysis.hallucinated_tables:
            lines.append("**🚨 Hallucination alert** — LLM mentioned tables NOT found by parser:")
            for t in analysis.hallucinated_tables:
                lines.append(f"- `{t}`")
            lines.append("")

        if analysis.candidate_tests:
            lines.append("**Candidate tests** *(LLM)*")
            for t in analysis.candidate_tests:
                lines.append(f"- {t}")
            lines.append("")

    lines.append("---")
    lines.append("")
    return "\n".join(lines)


def build_markdown(
    inventory: ObjectInventory,
    G: nx.MultiDiGraph,
    run: AnalysisRun,
) -> str:
    stats = compute(inventory, G, run)
    lines: list[str] = []

    lines += [
        "# PL/SQL Analysis Report",
        f"**Source:** `{inventory.source_dir}`  ",
        f"**Generated:** {stats['analyzed_at']}  ",
        f"**Model:** {stats['model_used']}",
        "",
        "## Executive Summary",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Objects analyzed | {stats['analyzed_objects']} |",
        f"| Tables referenced | {stats['total_tables']} |",
        f"| Migration risk flags | {stats['total_risks']} |",
        f"| Hallucination alerts | {stats['total_hallucinations']} |",
        "",
        "**Object types:**",
    ]
    for typ, cnt in sorted(stats["type_counts"].items()):
        lines.append(f"- {typ}: {cnt}")

    if stats["top_fan_in"]:
        lines += ["", "**Highest fan-in (most callers):**"]
        for name, count in stats["top_fan_in"]:
            lines.append(f"- `{name}`: {count} caller(s)")

    if stats["construct_counts"]:
        lines += ["", "**Oracle constructs detected:**"]
        for flag, cnt in sorted(stats["construct_counts"].items(), key=lambda x: -x[1]):
            lines.append(f"- `{flag}`: {cnt}")

    lines += [
        "",
        "## Call Graph",
        "",
        "```mermaid",
        export_call_graph(G),
        "```",
        "",
        "## Object → Table Access",
        "",
        "```mermaid",
        export_table_graph(G),
        "```",
        "",
        "## Objects",
        "",
    ]

    by_label = {k: v for k, v in run.results.items()}
    for obj in sorted(inventory.objects, key=lambda o: (o.object_type.value, o.name)):
        from pls_archeology.analysis.analyzer import _label
        label = _label(obj)
        lines.append(_obj_section(obj, by_label.get(label)))

    return "\n".join(lines)
