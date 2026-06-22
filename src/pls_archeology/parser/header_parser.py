"""
Extract object type, parameters, and return type from a PL/SQL DDL header.
Heuristic regex only — sqlglot doesn't reliably parse Oracle %TYPE anchoring
and IN OUT direction syntax, so we commit to HEURISTIC confidence here and
rely on sqlglot exclusively for SQL-statement table-ref extraction.
"""

from __future__ import annotations

import re
from .models import ExtractionConfidence, ObjectType, Parameter, ParameterDirection

_TYPE_MAP: dict[str, ObjectType] = {
    "PROCEDURE": ObjectType.PROCEDURE,
    "FUNCTION": ObjectType.FUNCTION,
    "PACKAGE": ObjectType.PACKAGE,
    "PACKAGE BODY": ObjectType.PACKAGE_BODY,
    "TRIGGER": ObjectType.TRIGGER,
    "VIEW": ObjectType.VIEW,
}

_DIR_MAP: dict[str, ParameterDirection] = {
    "IN OUT": ParameterDirection.IN_OUT,
    "IN": ParameterDirection.IN,
    "OUT": ParameterDirection.OUT,
}

# name  [IN OUT | IN | OUT]  type [DEFAULT value]
_PARAM_RE = re.compile(
    r"(\w+)\s+(IN\s+OUT|IN|OUT)\s+([\w.$%#]+)",
    re.IGNORECASE,
)

_RETURN_RE = re.compile(r"\bRETURN\s+([\w.$%#]+)", re.IGNORECASE)

# Identifiers that appear before IS/AS but are not parameters
_NON_PARAM = {
    "CREATE", "OR", "REPLACE", "PROCEDURE", "FUNCTION", "PACKAGE",
    "BODY", "TRIGGER", "VIEW", "RETURN", "AS", "IS",
}


def normalize_obj_type(raw: str) -> ObjectType:
    key = re.sub(r"\s+", " ", raw).upper().strip()
    return _TYPE_MAP.get(key, ObjectType.PROCEDURE)


def parse_header(
    raw_type: str, source: str
) -> tuple[list[Parameter], str | None, ExtractionConfidence]:
    """Return (parameters, return_type, confidence)."""
    obj_type = normalize_obj_type(raw_type)

    # Isolate the header: everything up to IS / AS / BEGIN
    boundary = re.search(r"\b(IS|AS|BEGIN)\b", source, re.IGNORECASE)
    header = source[: boundary.start()] if boundary else source[:600]

    return_type: str | None = None
    if obj_type == ObjectType.FUNCTION:
        rm = _RETURN_RE.search(header)
        return_type = rm.group(1) if rm else None

    params: list[Parameter] = []
    seen: set[str] = set()
    for m in _PARAM_RE.finditer(header):
        name = m.group(1)
        if name.upper() in _NON_PARAM or name.upper() in seen:
            continue
        seen.add(name.upper())
        direction_raw = re.sub(r"\s+", " ", m.group(2)).upper().strip()
        direction = _DIR_MAP.get(direction_raw, ParameterDirection.IN)
        data_type = m.group(3)
        params.append(
            Parameter(
                name=name,
                direction=direction,
                data_type=data_type,
                confidence=ExtractionConfidence.HEURISTIC,
            )
        )

    return params, return_type, ExtractionConfidence.HEURISTIC
