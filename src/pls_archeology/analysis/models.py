from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pydantic import BaseModel, Field


class AnalysisTableRef(BaseModel):
    table_name: str
    access: str  # "read" | "write" | "read_write"


class ObjectAnalysis(BaseModel):
    object_name: str
    object_type: str
    parent_package: str | None = None
    purpose: str = ""
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    side_effects: list[str] = Field(default_factory=list)
    tables_touched: list[AnalysisTableRef] = Field(default_factory=list)
    logic_summary: list[str] = Field(default_factory=list)
    migration_risk_flags: list[str] = Field(default_factory=list)
    candidate_tests: list[str] = Field(default_factory=list)
    # Computed after LLM call — tables the LLM named that the parser did NOT find
    hallucinated_tables: list[str] = Field(default_factory=list)


class AnalysisError(Exception):
    def __init__(self, message: str, raw: str = ""):
        super().__init__(message)
        self.raw = raw


class AnalysisRun(BaseModel):
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    analyzed_at: datetime = Field(default_factory=lambda: datetime.now(tz=timezone.utc))
    source_dir: str
    model_used: str = "mock"
    results: dict[str, ObjectAnalysis] = Field(default_factory=dict)
    errors: dict[str, str] = Field(default_factory=dict)
