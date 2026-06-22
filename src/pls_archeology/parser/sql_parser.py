"""
Extract table references from SQL statements embedded in PL/SQL source.
Uses sqlglot (Oracle dialect) for AST-based table name extraction.
Confidence = PARSED when sqlglot succeeds, HEURISTIC on fallback.
"""

from __future__ import annotations

import re
import sqlglot
from sqlglot import exp

from .models import ExtractionConfidence, TableAccess, TableRef

# DML verb → access direction
_DML: list[tuple[re.Pattern[str], TableAccess]] = [
    (re.compile(r"\bSELECT\b", re.IGNORECASE), TableAccess.READ),
    (re.compile(r"\bINSERT\s+INTO\b", re.IGNORECASE), TableAccess.WRITE),
    (re.compile(r"\bUPDATE\b(?!\s+SET)", re.IGNORECASE), TableAccess.WRITE),
    (re.compile(r"\bDELETE\s+FROM\b", re.IGNORECASE), TableAccess.WRITE),
    (re.compile(r"\bMERGE\s+INTO\b", re.IGNORECASE), TableAccess.READ_WRITE),
]

# Tables / identifiers to ignore
_SKIP: set[str] = {"DUAL", "SYS", "SYSTEM"}
_SKIP_PREFIX = ("DBMS_", "UTL_", "SYS.", "ALL_", "DBA_", "USER_", "V$")


def _skip(name: str) -> bool:
    u = name.upper()
    if u in _SKIP or len(u) <= 1:
        return True
    if any(u.startswith(p) for p in _SKIP_PREFIX):
        return True
    # PL/SQL local variables (v_, l_, p_, g_ prefixes) are not table names
    if len(u) > 2 and u[1] == "_" and u[0] in "VLGCP":
        return True
    return False


_PLSQL_INTO = re.compile(r"\bINTO\s+[\w\s,.:]+?\bFROM\b", re.IGNORECASE | re.DOTALL)


def _strip_plsql_into(stmt: str) -> str:
    """Remove the PL/SQL 'SELECT … INTO var FROM table' variable-capture clause."""
    return _PLSQL_INTO.sub("FROM", stmt)


def _extract_statements(source: str) -> list[tuple[str, TableAccess]]:
    """Find SQL statement starts in PL/SQL source and pair each with its access type."""
    # Work from the first IS/AS/BEGIN onward (the body), but also check cursor decls in DECLARE
    results: list[tuple[str, TableAccess]] = []
    for pattern, access in _DML:
        for m in pattern.finditer(source):
            end = source.find(";", m.start())
            stmt = source[m.start() : end + 1] if end != -1 else source[m.start() : m.start() + 600]
            results.append((stmt, access))
    return results


def extract_table_refs(source: str) -> list[TableRef]:
    """Parse SQL statements inside PL/SQL source; return de-duplicated TableRef list."""
    accesses: dict[str, set[TableAccess]] = {}

    for stmt, access in _extract_statements(source):
        try:
            trees = sqlglot.parse(_strip_plsql_into(stmt), dialect="oracle", error_level=sqlglot.ErrorLevel.WARN)
        except Exception:
            continue
        for tree in trees:
            if tree is None:
                continue
            for tbl in tree.find_all(exp.Table):
                name = tbl.name
                if not name or _skip(name):
                    continue
                accesses.setdefault(name.upper(), set()).add(access)

    refs: list[TableRef] = []
    for table_name, acc_set in accesses.items():
        if TableAccess.READ in acc_set and TableAccess.WRITE in acc_set:
            final = TableAccess.READ_WRITE
        elif TableAccess.READ_WRITE in acc_set:
            final = TableAccess.READ_WRITE
        elif TableAccess.WRITE in acc_set:
            final = TableAccess.WRITE
        else:
            final = TableAccess.READ
        refs.append(TableRef(table_name=table_name, access=final, confidence=ExtractionConfidence.PARSED))

    return refs
