"""
Orchestrate per-object LLM analysis.

Flow per object:
  assemble_prompt → client.complete → parse JSON → validate → cross-check tables
"""

from __future__ import annotations

import json
import re
import warnings
import networkx as nx

from pls_archeology.parser.models import ObjectInventory, ObjectType, PlsqlObject
from .client import LLMClient
from .context import assemble_prompt
from .models import AnalysisError, AnalysisRun, AnalysisTableRef, ObjectAnalysis

_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```")


def _strip_fences(text: str) -> str:
    m = _FENCE_RE.search(text)
    return m.group(1).strip() if m else text.strip()


def _parse(raw: str) -> dict:
    return json.loads(_strip_fences(raw))


def _cross_check(llm_tables: list[AnalysisTableRef], obj: PlsqlObject) -> list[str]:
    """Return table names the LLM named that the static parser did NOT find."""
    static = {r.table_name.upper() for r in obj.table_refs}
    llm    = {t.table_name.upper() for t in llm_tables}
    return sorted(llm - static)


def _should_analyze(obj: PlsqlObject) -> bool:
    """Skip the top-level PACKAGE BODY container — its sub-objects are analyzed individually."""
    return obj.object_type != ObjectType.PACKAGE_BODY


def _label(obj: PlsqlObject) -> str:
    return f"{obj.parent_package}.{obj.name}" if obj.parent_package else obj.name


def analyze_object(
    obj: PlsqlObject,
    inventory: ObjectInventory,
    G: nx.MultiDiGraph,
    client: LLMClient,
) -> ObjectAnalysis:
    system, user = assemble_prompt(obj, inventory, G)

    # First attempt
    try:
        raw = client.complete(system, user)
        data = _parse(raw)
    except (json.JSONDecodeError, ValueError):
        # Retry once with an explicit reminder appended to the user message
        retry_user = user + (
            "\n\nREMINDER: Call the analyze_plsql_object tool with a valid JSON object."
        )
        raw2 = client.complete(system, retry_user)
        try:
            data = _parse(raw2)
        except (json.JSONDecodeError, ValueError) as exc:
            raise AnalysisError(
                f"JSON parse failed after retry for {_label(obj)}", raw2
            ) from exc

    tables = [AnalysisTableRef(**t) for t in data.get("tables_touched", [])]

    return ObjectAnalysis(
        object_name=obj.name,
        object_type=obj.object_type.value,
        parent_package=obj.parent_package,
        purpose=data.get("purpose", ""),
        inputs=data.get("inputs", []),
        outputs=data.get("outputs", []),
        side_effects=data.get("side_effects", []),
        tables_touched=tables,
        logic_summary=data.get("logic_summary", []),
        migration_risk_flags=data.get("migration_risk_flags", []),
        candidate_tests=data.get("candidate_tests", []),
        hallucinated_tables=_cross_check(tables, obj),
    )


def analyze_inventory(
    inventory: ObjectInventory,
    G: nx.MultiDiGraph,
    client: LLMClient,
    model_used: str = "mock",
) -> AnalysisRun:
    run = AnalysisRun(source_dir=inventory.source_dir, model_used=model_used)

    for obj in inventory.objects:
        if not _should_analyze(obj):
            continue
        key = _label(obj)
        try:
            run.results[key] = analyze_object(obj, inventory, G, client)
        except Exception as exc:
            warnings.warn(f"Analysis failed for {key}: {exc}")
            run.errors[key] = str(exc)

    return run
