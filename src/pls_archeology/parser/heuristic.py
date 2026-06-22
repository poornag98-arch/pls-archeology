"""
Regex-based heuristic extractors for:
  - call edges  (pkg.proc() or bare proc() patterns in the body)
  - oracle constructs (ROWNUM, CONNECT BY, DBMS_*, NEXTVAL, etc.)
All results carry confidence=HEURISTIC.
"""

from __future__ import annotations

import re
from .models import CallEdge, ExtractionConfidence

# Oracle built-in functions / SQL keywords — exclude from call edges
_BUILTINS: frozenset[str] = frozenset({
    "NVL", "NVL2", "COALESCE", "DECODE", "NULLIF",
    "TO_DATE", "TO_NUMBER", "TO_CHAR", "TO_TIMESTAMP", "TO_CLOB",
    "TRUNC", "ROUND", "CEIL", "FLOOR", "ABS", "MOD", "POWER", "SQRT",
    "UPPER", "LOWER", "TRIM", "LTRIM", "RTRIM", "LPAD", "RPAD",
    "SUBSTR", "SUBSTRB", "INSTR", "LENGTH", "REPLACE", "TRANSLATE",
    "REGEXP_REPLACE", "REGEXP_LIKE", "REGEXP_SUBSTR", "REGEXP_INSTR", "REGEXP_COUNT",
    "ADD_MONTHS", "MONTHS_BETWEEN", "NEXT_DAY", "LAST_DAY", "EXTRACT",
    "SYSDATE", "SYSTIMESTAMP", "CURRENT_DATE", "CURRENT_TIMESTAMP",
    "SYS_CONTEXT", "SYS_GUID", "UID", "USER",
    "RAISE_APPLICATION_ERROR", "RAISE",
    "COUNT", "SUM", "MAX", "MIN", "AVG", "STDDEV", "VARIANCE",
    "ROW_NUMBER", "RANK", "DENSE_RANK", "NTILE", "LEAD", "LAG",
    "FIRST_VALUE", "LAST_VALUE", "LISTAGG", "WM_CONCAT",
    "GREATEST", "LEAST", "SIGN",
    "HEXTORAW", "RAWTOHEX", "ROWIDTOCHAR", "CHARTOROWID",
    "CAST", "CONVERT", "VALUE",
    "INSERT", "UPDATE", "DELETE", "SELECT", "FROM", "WHERE",
    "INTO", "VALUES", "SET", "TABLE", "JOIN", "ON",
    "COMMIT", "ROLLBACK", "NULL", "OPEN", "CLOSE", "FETCH",
    "IF", "THEN", "ELSIF", "ELSE", "END", "LOOP", "WHILE", "FOR",
    "CASE", "WHEN", "EXCEPTION", "BEGIN", "DECLARE",
    "IN", "OUT", "RETURN", "TYPE", "SUBTYPE", "RECORD", "CURSOR",
    "EXCEPTION_INIT", "PRAGMA", "LEVEL", "ROWTYPE", "BULK", "COLLECT",
    "FORALL", "PIPE", "PIPELINED", "PARALLEL_ENABLE", "DETERMINISTIC",
})

# package.proc( or bare_proc(
_CALL_RE = re.compile(r"\b(?:(\w+)\.)?(\w+)\s*\(", re.IGNORECASE)

# Oracle-specific construct patterns
_ORACLE_FLAGS: list[tuple[str, re.Pattern[str]]] = [
    ("rownum",            re.compile(r"\bROWNUM\b", re.IGNORECASE)),
    ("connect_by",        re.compile(r"\bCONNECT\s+BY\b", re.IGNORECASE)),
    ("dbms_output",       re.compile(r"\bDBMS_OUTPUT\b", re.IGNORECASE)),
    ("dbms_utility",      re.compile(r"\bDBMS_UTILITY\b", re.IGNORECASE)),
    ("dbms_scheduler",    re.compile(r"\bDBMS_SCHEDULER\b", re.IGNORECASE)),
    ("dbms_job",          re.compile(r"\bDBMS_JOB\b", re.IGNORECASE)),
    ("sequence_nextval",  re.compile(r"\b\w+\.NEXTVAL\b", re.IGNORECASE)),
    ("sequence_currval",  re.compile(r"\b\w+\.CURRVAL\b", re.IGNORECASE)),
    ("pragma",            re.compile(r"\bPRAGMA\b", re.IGNORECASE)),
    ("sys_context",       re.compile(r"\bSYS_CONTEXT\b", re.IGNORECASE)),
    ("percent_type",      re.compile(r"\w+%TYPE\b", re.IGNORECASE)),
    ("percent_rowtype",   re.compile(r"\w+%ROWTYPE\b", re.IGNORECASE)),
    ("hierarchical_query", re.compile(r"\bSTART\s+WITH\b", re.IGNORECASE)),
]


def _clean_body(text: str) -> str:
    """Strip string literals and line comments to cut false-positive call matches."""
    text = re.sub(r"'[^'\n]*'", "''", text)      # single-quoted literals
    text = re.sub(r"--[^\n]*", "", text)          # line comments
    return text


_DML_PRECEDING = re.compile(r"\b(INTO|FROM|JOIN|TABLE)\s*$", re.IGNORECASE)


def extract_call_edges(source: str) -> list[CallEdge]:
    boundary = re.search(r"\b(IS|AS|BEGIN)\b", source, re.IGNORECASE)
    body = _clean_body(source[boundary.start():] if boundary else source)

    edges: list[CallEdge] = []
    seen: set[tuple[str | None, str]] = set()

    for m in _CALL_RE.finditer(body):
        pkg = m.group(1)
        proc = m.group(2)

        if proc.upper() in _BUILTINS:
            continue
        if pkg and (pkg.upper().startswith("DBMS_") or pkg.upper().startswith("UTL_")):
            continue

        # Skip if preceded immediately by a DML table-context keyword
        preceding = body[max(0, m.start() - 60) : m.start()]
        if _DML_PRECEDING.search(preceding):
            continue

        key = (pkg.upper() if pkg else None, proc.upper())
        if key in seen:
            continue
        seen.add(key)

        line_hint = source[: m.start()].count("\n") + 1
        edges.append(
            CallEdge(
                callee_name=proc,
                callee_package=pkg,
                line_hint=line_hint,
                confidence=ExtractionConfidence.HEURISTIC,
            )
        )

    return edges


def extract_oracle_flags(source: str) -> list[str]:
    return [flag for flag, pattern in _ORACLE_FLAGS if pattern.search(source)]
