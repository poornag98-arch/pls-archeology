"""JSON serialisation and SQLite persistence for ObjectInventory."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .models import ObjectInventory

_SCHEMA = """
CREATE TABLE IF NOT EXISTS objects (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    object_type           TEXT NOT NULL,
    name                  TEXT NOT NULL,
    parent_package        TEXT,
    return_type           TEXT,
    file_path             TEXT NOT NULL,
    start_line            INTEGER NOT NULL,
    end_line              INTEGER NOT NULL,
    raw_source            TEXT NOT NULL,
    extraction_confidence TEXT NOT NULL,
    extracted_at          TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS parameters (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    object_id    INTEGER NOT NULL REFERENCES objects(id),
    position     INTEGER NOT NULL,
    name         TEXT NOT NULL,
    direction    TEXT NOT NULL,
    data_type    TEXT NOT NULL,
    default_val  TEXT,
    confidence   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS table_refs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    object_id  INTEGER NOT NULL REFERENCES objects(id),
    table_name TEXT NOT NULL,
    access     TEXT NOT NULL,
    confidence TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS call_edges (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    caller_id      INTEGER NOT NULL REFERENCES objects(id),
    callee_name    TEXT NOT NULL,
    callee_package TEXT,
    line_hint      INTEGER,
    confidence     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS oracle_constructs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    object_id  INTEGER NOT NULL REFERENCES objects(id),
    construct  TEXT NOT NULL
);
"""


# ── JSON ─────────────────────────────────────────────────────────────────────

def to_json(inventory: ObjectInventory, indent: int = 2) -> str:
    return inventory.model_dump_json(indent=indent)


def from_json(data: str) -> ObjectInventory:
    return ObjectInventory.model_validate_json(data)


# ── SQLite ────────────────────────────────────────────────────────────────────

def persist(inventory: ObjectInventory, db_path: str | Path) -> None:
    conn = sqlite3.connect(db_path)
    conn.executescript(_SCHEMA)
    ts = inventory.extracted_at.isoformat()

    with conn:
        for obj in inventory.objects:
            cur = conn.execute(
                """INSERT INTO objects
                   (object_type, name, parent_package, return_type,
                    file_path, start_line, end_line, raw_source,
                    extraction_confidence, extracted_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    obj.object_type.value, obj.name, obj.parent_package,
                    obj.return_type, obj.location.file_path,
                    obj.location.start_line, obj.location.end_line,
                    obj.raw_source, obj.extraction_confidence.value, ts,
                ),
            )
            oid = cur.lastrowid
            for i, p in enumerate(obj.parameters):
                conn.execute(
                    "INSERT INTO parameters (object_id,position,name,direction,data_type,default_val,confidence) VALUES (?,?,?,?,?,?,?)",
                    (oid, i, p.name, p.direction.value, p.data_type, p.default, p.confidence.value),
                )
            for ref in obj.table_refs:
                conn.execute(
                    "INSERT INTO table_refs (object_id,table_name,access,confidence) VALUES (?,?,?,?)",
                    (oid, ref.table_name, ref.access.value, ref.confidence.value),
                )
            for edge in obj.call_edges:
                conn.execute(
                    "INSERT INTO call_edges (caller_id,callee_name,callee_package,line_hint,confidence) VALUES (?,?,?,?,?)",
                    (oid, edge.callee_name, edge.callee_package, edge.line_hint, edge.confidence.value),
                )
            for flag in obj.oracle_flags:
                conn.execute(
                    "INSERT INTO oracle_constructs (object_id,construct) VALUES (?,?)",
                    (oid, flag),
                )
    conn.close()


def load_objects_from_db(db_path: str | Path) -> list[dict]:
    """Return raw rows from the objects table (useful for round-trip verification)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM objects").fetchall()
    conn.close()
    return [dict(r) for r in rows]
