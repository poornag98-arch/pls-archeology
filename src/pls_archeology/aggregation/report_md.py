"""Generate a Markdown report from inventory + graph + analysis run."""

from __future__ import annotations

import networkx as nx

from pls_archeology.analysis.models import AnalysisRun, ObjectAnalysis
from pls_archeology.graph.mermaid import export_call_graph, export_table_graph
from pls_archeology.parser.models import ObjectInventory, PlsqlObject
from pls_archeology.parser.scorecard import Scorecard
from pls_archeology.parser.transpiler import ObjectTranspilation
from pls_archeology.analysis.pg_drafter import MigrationDraft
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
    scorecard: Scorecard | None = None,
    transpilations: dict[str, ObjectTranspilation] | None = None,
    drafts: dict[str, MigrationDraft] | None = None,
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

    if scorecard:
        r = scorecard.rollup
        lines += [
            "",
            "## Migration Complexity Scorecard",
            "",
            "> Scores derived from static analysis only — no LLM.",
            "",
            "| Complexity | Count | % |",
            "|------------|-------|---|",
            f"| 🟢 Low | {r.by_complexity.get('low', 0)} | {r.by_complexity_pct.get('low', 0)}% |",
            f"| 🟡 Medium | {r.by_complexity.get('medium', 0)} | {r.by_complexity_pct.get('medium', 0)}% |",
            f"| 🔴 High | {r.by_complexity.get('high', 0)} | {r.by_complexity_pct.get('high', 0)}% |",
            "",
        ]
        if r.top_constructs:
            lines.append("**Most common Oracle constructs:**")
            for c in r.top_constructs[:6]:
                lines.append(f"- `{c['id']}` — {c['label']} ({c['count']} object(s))")
            lines.append("")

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
    sc_scores = scorecard.scores if scorecard else {}
    tp_map    = transpilations or {}
    dr_map    = drafts or {}
    for obj in sorted(inventory.objects, key=lambda o: (o.object_type.value, o.name)):
        from pls_archeology.analysis.analyzer import _label
        label = _label(obj)
        ms = sc_scores.get(label)
        section = _obj_section(obj, by_label.get(label))
        if ms and ms.construct_hits:
            badge = {"low": "🟢 LOW", "medium": "🟡 MEDIUM", "high": "🔴 HIGH"}.get(
                ms.complexity.value, ms.complexity.value
            )
            hits = ", ".join(f"`{h.construct_id}`" for h in ms.construct_hits)
            sc_line = f"\n**Migration complexity** *(parser)*: {badge} (score {ms.raw_score}) — {hits}\n"
            first_newline = section.index("\n")
            section = section[:first_newline] + sc_line + section[first_newline:]

        draft = dr_map.get(label)
        if draft:
            effort = draft.effort
            effort_icon = {"trivial": "🟢", "low": "🔵", "medium": "🟡", "high": "🟠", "very_high": "🔴"}.get(
                effort.level.value, "⚪"
            )
            section = section.rstrip("\n") + (
                f"\n\n**Effort estimate** *(parser)*: "
                f"{effort_icon} {effort.level.value.upper()} "
                f"~{effort.person_days} (score {effort.combined_score})\n"
                f"_{effort.rationale}_\n\n"
                f"> !! DRAFT — auto-generated; requires human review before use in production. !!\n\n"
                f"```sql\n{draft.draft_code.strip()}\n```\n"
            )
            if draft.notes:
                section += "\n**Migration notes** *(LLM draft)*:\n"
                section += "\n".join(f"- {n}" for n in draft.notes) + "\n"
            if draft.untranslated_items:
                section += "\n**Still requires manual attention**:\n"
                section += "\n".join(f"- {i}" for i in draft.untranslated_items) + "\n"
            section += "\n---\n\n"

        ot = tp_map.get(label)
        if ot:
            xp_lines = []
            if ot.transpiled:
                xp_lines.append(f"\n**SQL transpilation** *(sqlglot)*: "
                                 f"{ot.statements_changed}/{ot.statements_attempted} statement(s) changed\n")
                for r in ot.transpiled[:2]:
                    xp_lines.append(f"\n*Before (Oracle):*\n```sql\n{r.original_sql.strip()}\n```")
                    xp_lines.append(f"*After (PostgreSQL):*\n```sql\n{r.postgres_sql.strip()}\n```\n")
            if ot.gaps:
                xp_lines.append(f"\n**Cannot auto-transpile** *(parser)*: "
                                 f"{len(ot.gaps)} item(s) require manual rewrite\n")
                for g in ot.gaps:
                    xp_lines.append(f"- `{g.construct_id}` — {g.label}: {g.reason}")
                xp_lines.append("")
            section = section.rstrip("\n") + "\n" + "\n".join(xp_lines) + "\n---\n\n"

        lines.append(section)

    return "\n".join(lines)
