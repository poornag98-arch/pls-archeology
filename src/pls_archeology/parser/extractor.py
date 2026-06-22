"""
Orchestrator: scan → split → parse → assemble ObjectInventory.
Never crashes on a bad file; emits warnings and continues.
"""

from __future__ import annotations

import warnings
from pathlib import Path

from .file_scanner import scan_directory
from .header_parser import normalize_obj_type, parse_header
from .heuristic import extract_call_edges, extract_oracle_flags
from .models import (
    ExtractionConfidence,
    ObjectInventory,
    ObjectType,
    PlsqlObject,
    SourceLocation,
)
from .splitter import ObjectBlock, split_file
from .sql_parser import extract_table_refs

_TYPE_MAP: dict[str, ObjectType] = {
    "PROCEDURE": ObjectType.PROCEDURE,
    "FUNCTION": ObjectType.FUNCTION,
    "PACKAGE": ObjectType.PACKAGE,
    "PACKAGE BODY": ObjectType.PACKAGE_BODY,
    "TRIGGER": ObjectType.TRIGGER,
    "VIEW": ObjectType.VIEW,
}


def _block_to_plsql_object(block: ObjectBlock) -> PlsqlObject:
    obj_type = _TYPE_MAP.get(block.obj_type.upper(), ObjectType.PROCEDURE)
    params, return_type, _ = parse_header(block.obj_type, block.raw)
    table_refs = extract_table_refs(block.raw)
    # Package-level blocks don't make calls themselves; sub-objects do.
    call_edges = [] if obj_type in (ObjectType.PACKAGE, ObjectType.PACKAGE_BODY) else extract_call_edges(block.raw)
    oracle_flags = extract_oracle_flags(block.raw)

    return PlsqlObject(
        object_type=obj_type,
        name=block.name,
        parent_package=block.parent_package,
        parameters=params,
        return_type=return_type,
        location=SourceLocation(
            file_path=block.file_path,
            start_line=block.start_line,
            end_line=block.end_line,
        ),
        raw_source=block.raw,
        table_refs=table_refs,
        call_edges=call_edges,
        oracle_flags=oracle_flags,
        extraction_confidence=ExtractionConfidence.HEURISTIC,
    )


def extract_inventory(source_dir: str | Path) -> ObjectInventory:
    source_dir = Path(source_dir)
    objects: list[PlsqlObject] = []

    for file_path, text in scan_directory(source_dir):
        try:
            blocks = split_file(file_path, text)
        except Exception as exc:
            warnings.warn(f"split failed for {file_path}: {exc}")
            continue

        for block in blocks:
            try:
                objects.append(_block_to_plsql_object(block))
            except Exception as exc:
                warnings.warn(f"extract failed for {block.name} in {file_path}: {exc}")

    return ObjectInventory(source_dir=str(source_dir), objects=objects)
