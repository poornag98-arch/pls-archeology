from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel, Field


class ObjectType(str, Enum):
    PROCEDURE = "procedure"
    FUNCTION = "function"
    PACKAGE = "package"
    PACKAGE_BODY = "package_body"
    TRIGGER = "trigger"
    VIEW = "view"


class ParameterDirection(str, Enum):
    IN = "IN"
    OUT = "OUT"
    IN_OUT = "IN OUT"


class ExtractionConfidence(str, Enum):
    PARSED = "parsed"
    HEURISTIC = "heuristic"


class TableAccess(str, Enum):
    READ = "read"
    WRITE = "write"
    READ_WRITE = "read_write"


class Parameter(BaseModel):
    name: str
    direction: ParameterDirection = ParameterDirection.IN
    data_type: str
    default: str | None = None
    confidence: ExtractionConfidence


class TableRef(BaseModel):
    table_name: str
    access: TableAccess
    confidence: ExtractionConfidence


class CallEdge(BaseModel):
    callee_name: str
    callee_package: str | None = None
    line_hint: int | None = None
    confidence: ExtractionConfidence = ExtractionConfidence.HEURISTIC


class SourceLocation(BaseModel):
    file_path: str
    start_line: int
    end_line: int


class PlsqlObject(BaseModel):
    object_type: ObjectType
    name: str
    parent_package: str | None = None
    parameters: list[Parameter] = Field(default_factory=list)
    return_type: str | None = None
    location: SourceLocation
    raw_source: str
    table_refs: list[TableRef] = Field(default_factory=list)
    call_edges: list[CallEdge] = Field(default_factory=list)
    oracle_flags: list[str] = Field(default_factory=list)
    extraction_confidence: ExtractionConfidence = ExtractionConfidence.HEURISTIC


class ObjectInventory(BaseModel):
    extracted_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    source_dir: str
    objects: list[PlsqlObject] = Field(default_factory=list)
