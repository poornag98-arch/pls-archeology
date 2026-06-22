"""
Split a PL/SQL source file into ObjectBlocks.

Pass 1 – regex on CREATE OR REPLACE boundaries to get top-level blocks.
Pass 2 – for PACKAGE BODY blocks, extract individual sub-object blocks using
          name-anchored END matching.  Results are marked heuristic.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

# Matches: CREATE [OR REPLACE] (type) name
_CREATE_RE = re.compile(
    r"CREATE\s+(?:OR\s+REPLACE\s+)?"
    r"(PACKAGE\s+BODY|PACKAGE|PROCEDURE|FUNCTION|TRIGGER|VIEW)\s+"
    r"(\w+)",
    re.IGNORECASE,
)

# Matches PROCEDURE/FUNCTION declarations inside a package body (indented ≥2 spaces)
_SUBOBJ_RE = re.compile(
    r"^\s{2,}(PROCEDURE|FUNCTION)\s+(\w+)\s*[\(\n\r]",
    re.IGNORECASE | re.MULTILINE,
)

# A '/' terminator on its own line
_SLASH_RE = re.compile(r"^\s*/\s*$", re.MULTILINE)


@dataclass
class ObjectBlock:
    raw: str
    obj_type: str          # normalised: "PROCEDURE", "FUNCTION", "PACKAGE", "PACKAGE BODY", "TRIGGER"
    name: str
    parent_package: str | None
    file_path: str
    start_line: int        # 1-based
    end_line: int          # 1-based


def _line_of(text: str, pos: int) -> int:
    return text[:pos].count("\n") + 1


def _block_end(text: str, from_pos: int) -> int:
    m = _SLASH_RE.search(text, from_pos)
    return m.end() if m else len(text)


def _extract_subobjects(
    body: str,
    pkg_name: str,
    file_path: str,
    base_line: int,
) -> list[ObjectBlock]:
    blocks: list[ObjectBlock] = []
    seen: set[str] = set()

    for m in _SUBOBJ_RE.finditer(body):
        raw_type = m.group(1).upper()
        name = m.group(2)
        if name.upper() in seen:
            continue

        start_pos = m.start()
        start_line = base_line + body[:start_pos].count("\n")

        end_re = re.compile(
            r"^\s*END\s+" + re.escape(name) + r"\s*;",
            re.IGNORECASE | re.MULTILINE,
        )
        end_m = end_re.search(body, start_pos)
        if not end_m:
            continue

        end_line = base_line + body[: end_m.end()].count("\n")
        seen.add(name.upper())
        blocks.append(
            ObjectBlock(
                raw=body[start_pos : end_m.end()],
                obj_type=raw_type,
                name=name,
                parent_package=pkg_name,
                file_path=file_path,
                start_line=start_line,
                end_line=end_line,
            )
        )

    return blocks


def split_file(file_path: str | Path, text: str) -> list[ObjectBlock]:
    path_str = str(file_path)
    blocks: list[ObjectBlock] = []

    for m in _CREATE_RE.finditer(text):
        raw_type = re.sub(r"\s+", " ", m.group(1)).upper()
        name = m.group(2)
        start_pos = m.start()
        end_pos = _block_end(text, start_pos)

        raw = text[start_pos:end_pos]
        start_line = _line_of(text, start_pos)
        end_line = _line_of(text, end_pos)

        blocks.append(
            ObjectBlock(
                raw=raw,
                obj_type=raw_type,
                name=name,
                parent_package=None,
                file_path=path_str,
                start_line=start_line,
                end_line=end_line,
            )
        )

        if raw_type == "PACKAGE BODY":
            blocks.extend(
                _extract_subobjects(raw, name, path_str, start_line)
            )

    return blocks
