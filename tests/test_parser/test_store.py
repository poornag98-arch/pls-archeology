"""JSON round-trip and SQLite persistence tests."""

import json
import tempfile
from pathlib import Path

import pytest
from pls_archeology.parser.extractor import extract_inventory
from pls_archeology.parser.store import from_json, load_objects_from_db, persist, to_json


@pytest.fixture(scope="module")
def inventory(fixtures_dir):
    return extract_inventory(fixtures_dir)


def test_json_round_trip(inventory):
    blob = to_json(inventory)
    data = json.loads(blob)
    assert "objects" in data
    assert len(data["objects"]) == len(inventory.objects)

    reloaded = from_json(blob)
    assert len(reloaded.objects) == len(inventory.objects)
    names_orig = {o.name for o in inventory.objects}
    names_new = {o.name for o in reloaded.objects}
    assert names_orig == names_new


def test_json_preserves_table_refs(inventory):
    blob = to_json(inventory)
    reloaded = from_json(blob)
    orig_refs = {
        (o.name, r.table_name)
        for o in inventory.objects
        for r in o.table_refs
    }
    new_refs = {
        (o.name, r.table_name)
        for o in reloaded.objects
        for r in o.table_refs
    }
    assert orig_refs == new_refs


def test_sqlite_persist_and_reload(inventory):
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)

    try:
        persist(inventory, db_path)
        rows = load_objects_from_db(db_path)
        assert len(rows) == len(inventory.objects)
        db_names = {r["name"] for r in rows}
        inv_names = {o.name for o in inventory.objects}
        assert db_names == inv_names
    finally:
        db_path.unlink(missing_ok=True)


def test_sqlite_parameters_persisted(inventory):
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)

    import sqlite3
    try:
        persist(inventory, db_path)
        conn = sqlite3.connect(db_path)
        rows = conn.execute("SELECT * FROM parameters").fetchall()
        conn.close()
        assert len(rows) > 0
    finally:
        db_path.unlink(missing_ok=True)


def test_sqlite_call_edges_persisted(inventory):
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)

    import sqlite3
    try:
        persist(inventory, db_path)
        conn = sqlite3.connect(db_path)
        rows = conn.execute(
            "SELECT callee_name FROM call_edges WHERE callee_name = 'archive_old_orders'"
        ).fetchall()
        conn.close()
        assert rows, "archive_old_orders call edge not found in DB"
    finally:
        db_path.unlink(missing_ok=True)
