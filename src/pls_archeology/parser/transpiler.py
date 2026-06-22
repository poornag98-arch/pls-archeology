"""
Oracle → PostgreSQL transpilation using sqlglot.

For each PL/SQL object:
  1. Extract embedded SQL statements from the raw source
  2. Attempt transpilation via sqlglot (oracle → postgres)
  3. Collect before/after pairs where the output actually changed
  4. Detect constructs that cannot be automatically transpiled, with reasons

This is a purely static operation — no LLM involved.
The gap list is intentionally broader than "sqlglot failed":
it covers all Oracle-specific constructs that need human attention
even when sqlglot produced *some* output.
"""

from __future__ import annotations

import re
import sqlglot
from pydantic import BaseModel, Field

from .models import ObjectInventory, ObjectType, PlsqlObject


# ── Models ────────────────────────────────────────────────────────────────────

class TranspilationResult(BaseModel):
    original_sql: str
    postgres_sql: str
    changed: bool
    note: str = ""   # advisory when a known-risky conversion was applied


class TranspilationGap(BaseModel):
    construct_id: str
    label: str
    reason: str
    fragment: str = ""   # short source excerpt for context


class ObjectTranspilation(BaseModel):
    object_name: str
    object_type: str
    parent_package: str | None = None
    transpiled: list[TranspilationResult] = Field(default_factory=list)
    gaps: list[TranspilationGap] = Field(default_factory=list)
    statements_attempted: int = 0
    statements_changed: int = 0


# ── Gap detectors ─────────────────────────────────────────────────────────────
# (construct_id, human label, reason for manual review, regex | None)
# None regex → special-cased by object type.

_GAP_DETECTORS: list[tuple[str, str, str, re.Pattern | None]] = [
    ("connect_by",
     "CONNECT BY hierarchical query",
     "No direct SQL equivalent in PostgreSQL. "
     "Rewrite as a recursive CTE: WITH RECURSIVE … SELECT … UNION ALL SELECT … "
     "sqlglot may attempt a conversion but the result requires semantic verification.",
     re.compile(r"\bCONNECT\s+BY\b", re.IGNORECASE)),

    ("rownum",
     "ROWNUM pagination / filtering",
     "ROWNUM is Oracle-specific. "
     "Use FETCH FIRST n ROWS ONLY or a subquery with ROW_NUMBER() OVER (). "
     "sqlglot converts WHERE ROWNUM <= n to LIMIT n but verify ORDER BY semantics.",
     re.compile(r"\bROWNUM\b", re.IGNORECASE)),

    ("dbms_output",
     "DBMS_OUTPUT calls",
     "No PostgreSQL equivalent. "
     "Replace DBMS_OUTPUT.PUT_LINE(msg) with RAISE NOTICE '%', msg in PL/pgSQL.",
     re.compile(r"\bDBMS_OUTPUT\b", re.IGNORECASE)),

    ("dbms_utility",
     "DBMS_UTILITY calls",
     "No PostgreSQL equivalent. "
     "Use GET STACKED DIAGNOSTICS text_var = MESSAGE_TEXT or RETURNED_SQLSTATE.",
     re.compile(r"\bDBMS_UTILITY\b", re.IGNORECASE)),

    ("dbms_other",
     "Other DBMS_* package calls",
     "Oracle DBMS_* packages have no direct PostgreSQL equivalents. "
     "Each must be mapped to a PostgreSQL extension or replaced with application-layer code.",
     re.compile(r"\bDBMS_(?!OUTPUT\b|UTILITY\b)\w+", re.IGNORECASE)),

    ("utl_package",
     "UTL_* package calls",
     "Oracle UTL_* packages (UTL_FILE, UTL_HTTP, …) have no PostgreSQL equivalents. "
     "Replace with PostgreSQL extensions (pg_read_file, http extension, etc.).",
     re.compile(r"\bUTL_\w+", re.IGNORECASE)),

    ("sequence_nextval",
     "Sequence .NEXTVAL / .CURRVAL",
     "Oracle syntax seq.NEXTVAL must change to nextval('seq_name') in PostgreSQL. "
     "Consider GENERATED ALWAYS AS IDENTITY on the target column to remove the sequence.",
     re.compile(r"\b\w+\.(NEXTVAL|CURRVAL)\b", re.IGNORECASE)),

    ("raise_app_error",
     "RAISE_APPLICATION_ERROR",
     "Replace with RAISE EXCEPTION 'message' USING ERRCODE = 'P0001' "
     "(or a project-specific custom SQLSTATE) in PL/pgSQL.",
     re.compile(r"\bRAISE_APPLICATION_ERROR\b", re.IGNORECASE)),

    ("pragma_exception",
     "PRAGMA EXCEPTION_INIT",
     "PostgreSQL uses named exception conditions and SQLSTATE codes. "
     "Declare named exceptions in the DECLARE block; catch with WHEN name THEN.",
     re.compile(r"\bPRAGMA\s+EXCEPTION_INIT\b", re.IGNORECASE)),

    ("autonomous_transaction",
     "PRAGMA AUTONOMOUS_TRANSACTION",
     "PostgreSQL has no autonomous-transaction feature. "
     "Use a separate connection via the dblink extension, or a background worker.",
     re.compile(r"\bPRAGMA\s+AUTONOMOUS_TRANSACTION\b", re.IGNORECASE)),

    ("percent_type",
     "%TYPE / %ROWTYPE column-type anchoring",
     "PostgreSQL does not support %TYPE or %ROWTYPE. "
     "Replace with explicit type declarations or use a typed record variable.",
     re.compile(r"\w+%(?:ROW)?TYPE\b", re.IGNORECASE)),

    ("sys_context",
     "SYS_CONTEXT session-context function",
     "No PostgreSQL equivalent. "
     "Use SESSION_USER, CURRENT_USER, or application-set config parameters "
     "(current_setting() / SET LOCAL).",
     re.compile(r"\bSYS_CONTEXT\b", re.IGNORECASE)),

    ("trigger_predicates",
     "INSERTING / UPDATING / DELETING trigger predicates",
     "Replace with the TG_OP variable in a PostgreSQL trigger function "
     "(IF TG_OP = 'INSERT' THEN … ELSIF TG_OP = 'UPDATE' THEN …).",
     re.compile(r"\b(?:INSERTING|UPDATING|DELETING)\b", re.IGNORECASE)),

    ("bulk_collect",
     "BULK COLLECT / FORALL bulk DML",
     "Neither construct exists in PostgreSQL. "
     "Rewrite BULK COLLECT as a cursor loop, or use ARRAY() aggregation. "
     "Replace FORALL with a regular FOR loop or set-based DML with UNNEST().",
     re.compile(r"\bBULK\s+COLLECT\b|\bFORALL\b", re.IGNORECASE)),

    # Special-cased: matched via object type, not regex
    ("package_structure",
     "Oracle Package (spec / body)",
     "PostgreSQL has no package concept. "
     "Reorganise as schema-qualified functions; expose package constants as "
     "schema-level variables or a configuration table.",
     None),
]

# Constructs that, when found in a statement, warrant an advisory note
# even if sqlglot produced output.
_RISKY_NOTES: dict[str, str] = {
    "connect_by": "CONNECT BY → recursive CTE: verify hierarchical semantics.",
    "rownum":     "ROWNUM → LIMIT: verify ORDER BY and paging correctness.",
}


# ── Statement extraction ──────────────────────────────────────────────────────

_DML_PATTERNS = [
    re.compile(r"\bSELECT\b",        re.IGNORECASE),
    re.compile(r"\bINSERT\s+INTO\b",  re.IGNORECASE),
    re.compile(r"\bUPDATE\b",         re.IGNORECASE),
    re.compile(r"\bDELETE\s+FROM\b",  re.IGNORECASE),
    re.compile(r"\bMERGE\s+INTO\b",   re.IGNORECASE),
]

# PL/SQL SELECT ... INTO var FROM ... → strip the INTO clause before parsing
_PLSQL_INTO_RE = re.compile(
    r"\bINTO\s+[\w\s,.:]+?\bFROM\b", re.IGNORECASE | re.DOTALL
)

_MIN_WORDS = 4   # skip trivially short fragments


def _extract_statements(source: str) -> list[str]:
    stmts: list[str] = []
    seen: set[str] = set()

    for pattern in _DML_PATTERNS:
        for m in pattern.finditer(source):
            end = source.find(";", m.start())
            end = end + 1 if end != -1 else min(m.start() + 600, len(source))
            raw = source[m.start():end].strip()
            cleaned = _PLSQL_INTO_RE.sub("FROM", raw)
            if len(cleaned.split()) < _MIN_WORDS:
                continue
            key = re.sub(r"\s+", " ", cleaned.upper())
            if key not in seen:
                seen.add(key)
                stmts.append(cleaned)

    return stmts


# ── Transpilation ─────────────────────────────────────────────────────────────

def _advisory_note(stmt: str) -> str:
    upper = stmt.upper()
    for cid, note in _RISKY_NOTES.items():
        for id_, _, _, p in _GAP_DETECTORS:
            if id_ == cid and p and p.search(upper):
                return note
    return ""


def _transpile_stmt(stmt: str) -> TranspilationResult:
    try:
        results = sqlglot.transpile(
            stmt,
            read="oracle",
            write="postgres",
            pretty=False,
            error_level=sqlglot.ErrorLevel.WARN,
        )
        pg = results[0].strip() if results else stmt.strip()
    except Exception as exc:
        return TranspilationResult(
            original_sql=stmt,
            postgres_sql=stmt,
            changed=False,
            note=f"parse/transpile error: {exc}",
        )

    orig_norm = re.sub(r"\s+", " ", stmt).strip()
    pg_norm   = re.sub(r"\s+", " ", pg).strip()
    changed   = pg_norm.lower() != orig_norm.lower()

    return TranspilationResult(
        original_sql=stmt,
        postgres_sql=pg,
        changed=changed,
        note=_advisory_note(stmt) if changed else "",
    )


# ── Gap detection ─────────────────────────────────────────────────────────────

def _detect_gaps(obj: PlsqlObject) -> list[TranspilationGap]:
    gaps: list[TranspilationGap] = []
    seen: set[str] = set()
    source = obj.raw_source

    for cid, label, reason, pattern in _GAP_DETECTORS:
        if cid in seen:
            continue

        # Package-type gap: no regex, matched by object type
        if cid == "package_structure":
            if obj.object_type in (ObjectType.PACKAGE, ObjectType.PACKAGE_BODY):
                gaps.append(TranspilationGap(
                    construct_id=cid,
                    label=label,
                    reason=reason,
                    fragment=f"[object type: {obj.object_type.value}]",
                ))
                seen.add(cid)
            continue

        if pattern and (m := pattern.search(source)):
            start = max(0, m.start() - 8)
            end   = min(len(source), m.end() + 40)
            frag  = re.sub(r"\s+", " ", source[start:end]).strip()
            gaps.append(TranspilationGap(
                construct_id=cid,
                label=label,
                reason=reason,
                fragment=frag,
            ))
            seen.add(cid)

    return gaps


# ── Public API ────────────────────────────────────────────────────────────────

def _label(obj: PlsqlObject) -> str:
    return f"{obj.parent_package}.{obj.name}" if obj.parent_package else obj.name


def transpile_object(obj: PlsqlObject) -> ObjectTranspilation:
    """Transpile all SQL statements in obj and detect gaps."""
    stmts = _extract_statements(obj.raw_source)
    results = [_transpile_stmt(s) for s in stmts]
    changed = [r for r in results if r.changed]
    gaps    = _detect_gaps(obj)

    return ObjectTranspilation(
        object_name=obj.name,
        object_type=obj.object_type.value,
        parent_package=obj.parent_package,
        transpiled=changed,
        gaps=gaps,
        statements_attempted=len(results),
        statements_changed=len(changed),
    )


def transpile_inventory(inventory: ObjectInventory) -> dict[str, ObjectTranspilation]:
    """Return label → ObjectTranspilation for every scored object."""
    out: dict[str, ObjectTranspilation] = {}
    for obj in inventory.objects:
        if obj.object_type == ObjectType.PACKAGE_BODY and obj.parent_package is None:
            continue   # top-level container; sub-objects are processed individually
        out[_label(obj)] = transpile_object(obj)
    return out
