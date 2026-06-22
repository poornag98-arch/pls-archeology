"""
Migration-complexity scorecard — static layer only, no LLM.

Each Oracle-specific construct carries a weight.  The per-object score is the
sum of weights for all constructs found in the raw source.  The codebase rollup
groups objects into LOW / MEDIUM / HIGH buckets.

Thresholds
----------
  LOW    0–2   Minor Oracle-isms; straightforward migration
  MEDIUM 3–6   Targeted rewriting required
  HIGH   ≥7    Significant effort; manual review essential
"""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field

from .models import ObjectInventory, ObjectType, PlsqlObject


# ── Models ────────────────────────────────────────────────────────────────────

class ComplexityLevel(str, Enum):
    LOW    = "low"
    MEDIUM = "medium"
    HIGH   = "high"


class ConstructHit(BaseModel):
    construct_id: str
    label: str
    weight: int


class MigrationScore(BaseModel):
    object_name: str
    object_type: str
    parent_package: str | None = None
    construct_hits: list[ConstructHit] = Field(default_factory=list)
    raw_score: int = 0
    complexity: ComplexityLevel = ComplexityLevel.LOW
    rationale: str = ""


class ScorecardRollup(BaseModel):
    total_scored: int
    by_complexity: dict[str, int]
    by_complexity_pct: dict[str, float]
    top_constructs: list[dict]   # [{id, label, count}]
    hotspots: list[str]          # labels with highest raw_score


class Scorecard(BaseModel):
    scores: dict[str, MigrationScore] = Field(default_factory=dict)
    rollup: ScorecardRollup = Field(
        default_factory=lambda: ScorecardRollup(
            total_scored=0,
            by_complexity={"low": 0, "medium": 0, "high": 0},
            by_complexity_pct={"low": 0.0, "medium": 0.0, "high": 0.0},
            top_constructs=[],
            hotspots=[],
        )
    )


# ── Detector table ────────────────────────────────────────────────────────────
#  (construct_id, human label, weight, compiled regex | None)
#  None means the check is handled specially (e.g. object-type inspection).

_DETECTORS: list[tuple[str, str, int, re.Pattern | None]] = [
    # ── High-effort constructs (weight ≥ 3) ──────────────────────────────
    ("connect_by",
     "CONNECT BY hierarchical query",
     3,
     re.compile(r"\bCONNECT\s+BY\b", re.IGNORECASE)),

    ("autonomous_transaction",
     "PRAGMA AUTONOMOUS_TRANSACTION",
     3,
     re.compile(r"\bPRAGMA\s+AUTONOMOUS_TRANSACTION\b", re.IGNORECASE)),

    # ── Medium-effort constructs (weight 2) ──────────────────────────────
    ("rownum",
     "ROWNUM pagination / filtering",
     2,
     re.compile(r"\bROWNUM\b", re.IGNORECASE)),

    ("bulk_collect",
     "BULK COLLECT statement",
     2,
     re.compile(r"\bBULK\s+COLLECT\b", re.IGNORECASE)),

    ("forall",
     "FORALL bulk DML",
     2,
     re.compile(r"\bFORALL\b", re.IGNORECASE)),

    ("collection_type",
     "Oracle collection type (IS TABLE OF / VARRAY / NESTED TABLE)",
     2,
     re.compile(r"\bIS\s+(?:TABLE\s+OF|VARRAY\b|NESTED\s+TABLE\b)", re.IGNORECASE)),

    ("dbms_scheduler",
     "DBMS_SCHEDULER calls",
     2,
     re.compile(r"\bDBMS_SCHEDULER\b", re.IGNORECASE)),

    # ── Low-effort constructs (weight 1) ─────────────────────────────────
    ("sequence_nextval",
     "Sequence .NEXTVAL",
     1,
     re.compile(r"\b\w+\.NEXTVAL\b", re.IGNORECASE)),

    ("sequence_currval",
     "Sequence .CURRVAL",
     1,
     re.compile(r"\b\w+\.CURRVAL\b", re.IGNORECASE)),

    ("dbms_output",
     "DBMS_OUTPUT calls",
     1,
     re.compile(r"\bDBMS_OUTPUT\b", re.IGNORECASE)),

    ("dbms_utility",
     "DBMS_UTILITY calls",
     1,
     re.compile(r"\bDBMS_UTILITY\b", re.IGNORECASE)),

    # Matches any DBMS_* package NOT already covered by a specific detector
    ("dbms_other",
     "Other DBMS_* package call",
     1,
     re.compile(
         r"\bDBMS_(?!OUTPUT\b|UTILITY\b|SCHEDULER\b|JOB\b)\w+",
         re.IGNORECASE,
     )),

    ("utl_package",
     "UTL_* package call",
     1,
     re.compile(r"\bUTL_\w+", re.IGNORECASE)),

    ("sys_context",
     "SYS_CONTEXT (Oracle session-environment function)",
     1,
     re.compile(r"\bSYS_CONTEXT\b", re.IGNORECASE)),

    ("oracle_func",
     "Oracle-specific built-in function (NVL, DECODE, ADD_MONTHS, etc.)",
     1,
     re.compile(
         r"\b(?:NVL2?|DECODE|ADD_MONTHS|MONTHS_BETWEEN|LNNVL|NANVL|SYS_GUID)\s*\(",
         re.IGNORECASE,
     )),

    ("pragma_exception",
     "PRAGMA EXCEPTION_INIT (Oracle error-code mapping)",
     1,
     re.compile(r"\bPRAGMA\s+EXCEPTION_INIT\b", re.IGNORECASE)),

    ("raise_app_error",
     "RAISE_APPLICATION_ERROR (Oracle application-error raising)",
     1,
     re.compile(r"\bRAISE_APPLICATION_ERROR\b", re.IGNORECASE)),

    ("percent_type",
     "%TYPE / %ROWTYPE column-type anchoring",
     1,
     re.compile(r"\w+%(?:ROW)?TYPE\b", re.IGNORECASE)),

    ("trigger_predicates",
     "INSERTING / UPDATING / DELETING trigger conditional predicates",
     1,
     re.compile(r"\b(?:INSERTING|UPDATING|DELETING)\b", re.IGNORECASE)),

    # package_type handled separately below (object-type check, no regex)
]

_PACKAGE_OBJECT_TYPES = {ObjectType.PACKAGE, ObjectType.PACKAGE_BODY}

_LOW_MAX    = 2
_MEDIUM_MAX = 6   # score > _MEDIUM_MAX → HIGH


# ── Core functions ────────────────────────────────────────────────────────────

def _complexity(score: int) -> ComplexityLevel:
    if score <= _LOW_MAX:
        return ComplexityLevel.LOW
    if score <= _MEDIUM_MAX:
        return ComplexityLevel.MEDIUM
    return ComplexityLevel.HIGH


def _rationale(hits: list[ConstructHit], level: ComplexityLevel) -> str:
    if not hits:
        return "No Oracle-specific constructs detected; migration is straightforward."
    top = sorted(hits, key=lambda h: -h.weight)[:3]
    top_str = "; ".join(h.label for h in top)
    if level == ComplexityLevel.LOW:
        return f"Minor Oracle-isms only ({top_str}) — low rewrite effort expected."
    if level == ComplexityLevel.MEDIUM:
        return f"Moderate Oracle usage ({top_str}) — targeted rewriting required."
    return f"Heavy Oracle-specific code ({top_str}) — significant migration effort; manual review essential."


def _label(obj: PlsqlObject) -> str:
    return f"{obj.parent_package}.{obj.name}" if obj.parent_package else obj.name


def score_object(obj: PlsqlObject) -> MigrationScore:
    """Compute the migration score for one PL/SQL object from its raw source text."""
    hits: list[ConstructHit] = []
    seen_ids: set[str] = set()

    # Package / package-body structure is itself a migration concern
    if obj.object_type in _PACKAGE_OBJECT_TYPES:
        hits.append(ConstructHit(
            construct_id="package_type",
            label="Oracle Package structure (no direct PostgreSQL equivalent)",
            weight=1,
        ))
        seen_ids.add("package_type")

    source = obj.raw_source
    for cid, label, weight, pattern in _DETECTORS:
        if cid in seen_ids:
            continue
        if pattern is not None and pattern.search(source):
            hits.append(ConstructHit(construct_id=cid, label=label, weight=weight))
            seen_ids.add(cid)

    raw_score = sum(h.weight for h in hits)
    level = _complexity(raw_score)
    return MigrationScore(
        object_name=obj.name,
        object_type=obj.object_type.value,
        parent_package=obj.parent_package,
        construct_hits=hits,
        raw_score=raw_score,
        complexity=level,
        rationale=_rationale(hits, level),
    )


def build_scorecard(inventory: ObjectInventory) -> Scorecard:
    """Score every object in the inventory (skips PACKAGE_BODY containers)."""
    scores: dict[str, MigrationScore] = {}

    for obj in inventory.objects:
        # Top-level PACKAGE_BODY container is redundant with its sub-objects
        if obj.object_type == ObjectType.PACKAGE_BODY and obj.parent_package is None:
            continue
        scores[_label(obj)] = score_object(obj)

    # ── Rollup ────────────────────────────────────────────────────────────
    by_complexity: dict[str, int] = {l.value: 0 for l in ComplexityLevel}
    for ms in scores.values():
        by_complexity[ms.complexity.value] += 1

    total = len(scores)
    by_pct = {
        k: round(v / total * 100, 1) if total else 0.0
        for k, v in by_complexity.items()
    }

    # Construct frequency across all objects
    construct_freq: dict[str, tuple[str, int]] = {}  # id → (label, count)
    for ms in scores.values():
        for hit in ms.construct_hits:
            label, cnt = construct_freq.get(hit.construct_id, (hit.label, 0))
            construct_freq[hit.construct_id] = (label, cnt + 1)

    top_constructs = [
        {"id": cid, "label": lbl, "count": cnt}
        for cid, (lbl, cnt) in sorted(
            construct_freq.items(), key=lambda x: -x[1][1]
        )[:10]
    ]

    hotspots = [
        lbl
        for lbl, ms in sorted(scores.items(), key=lambda x: -x[1].raw_score)[:5]
        if ms.raw_score > 0
    ]

    rollup = ScorecardRollup(
        total_scored=total,
        by_complexity=by_complexity,
        by_complexity_pct=by_pct,
        top_constructs=top_constructs,
        hotspots=hotspots,
    )
    return Scorecard(scores=scores, rollup=rollup)
