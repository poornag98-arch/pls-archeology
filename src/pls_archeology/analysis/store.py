"""Persist and reload AnalysisRun (JSON + SQLite)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import AnalysisRun

_SCHEMA = """
CREATE TABLE IF NOT EXISTS analysis_results (
    id                        INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id                    TEXT NOT NULL,
    object_name               TEXT NOT NULL,
    object_type               TEXT NOT NULL,
    parent_package            TEXT,
    analyzed_at               TEXT NOT NULL,
    model_used                TEXT NOT NULL,
    purpose                   TEXT NOT NULL,
    logic_summary_json        TEXT NOT NULL,
    side_effects_json         TEXT NOT NULL,
    migration_risk_flags_json TEXT NOT NULL,
    candidate_tests_json      TEXT NOT NULL,
    inputs_json               TEXT NOT NULL,
    outputs_json              TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS analysis_table_refs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    result_id       INTEGER NOT NULL REFERENCES analysis_results(id),
    table_name      TEXT NOT NULL,
    access          TEXT NOT NULL,
    is_hallucinated INTEGER NOT NULL DEFAULT 0
);
"""


def to_json(run: AnalysisRun, indent: int = 2) -> str:
    return run.model_dump_json(indent=indent)


def from_json(data: str) -> AnalysisRun:
    return AnalysisRun.model_validate_json(data)


def persist(run: AnalysisRun, db_path: str | Path) -> None:
    conn = sqlite3.connect(db_path)
    conn.executescript(_SCHEMA)
    ts = run.analyzed_at.isoformat()

    with conn:
        for key, analysis in run.results.items():
            cur = conn.execute(
                """INSERT INTO analysis_results
                   (run_id, object_name, object_type, parent_package, analyzed_at,
                    model_used, purpose, logic_summary_json, side_effects_json,
                    migration_risk_flags_json, candidate_tests_json, inputs_json, outputs_json)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    run.run_id,
                    analysis.object_name,
                    analysis.object_type,
                    analysis.parent_package,
                    ts,
                    run.model_used,
                    analysis.purpose,
                    json.dumps(analysis.logic_summary),
                    json.dumps(analysis.side_effects),
                    json.dumps(analysis.migration_risk_flags),
                    json.dumps(analysis.candidate_tests),
                    json.dumps(analysis.inputs),
                    json.dumps(analysis.outputs),
                ),
            )
            rid = cur.lastrowid
            hallucinated = set(analysis.hallucinated_tables)
            for ref in analysis.tables_touched:
                conn.execute(
                    "INSERT INTO analysis_table_refs (result_id, table_name, access, is_hallucinated) VALUES (?,?,?,?)",
                    (rid, ref.table_name, ref.access, 1 if ref.table_name.upper() in hallucinated else 0),
                )
    conn.close()


def load_results(db_path: str | Path) -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM analysis_results").fetchall()
    conn.close()
    return [dict(r) for r in rows]
