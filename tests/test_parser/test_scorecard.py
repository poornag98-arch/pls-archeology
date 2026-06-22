"""
Verify that every injected non-portable Oracle construct in the fixtures
is detected and scored correctly by the static scorecard layer.
"""

import pytest
from pls_archeology.parser.extractor import extract_inventory
from pls_archeology.parser.scorecard import (
    ComplexityLevel,
    build_scorecard,
    score_object,
)


@pytest.fixture(scope="module")
def inventory(fixtures_dir):
    return extract_inventory(fixtures_dir)


@pytest.fixture(scope="module")
def scorecard(inventory):
    return build_scorecard(inventory)


@pytest.fixture(scope="module")
def by_label(scorecard):
    return scorecard.scores


# ── Helper ────────────────────────────────────────────────────────────────────

def _hit_ids(by_label, label: str) -> set[str]:
    ms = by_label.get(label)
    assert ms is not None, f"No score for {label!r}. Keys: {list(by_label)}"
    return {h.construct_id for h in ms.construct_hits}


# ── archive_old_orders ────────────────────────────────────────────────────────

def test_archive_proc_detects_rownum(by_label):
    assert "rownum" in _hit_ids(by_label, "archive_old_orders")


def test_archive_proc_detects_dbms_output(by_label):
    assert "dbms_output" in _hit_ids(by_label, "archive_old_orders")


def test_archive_proc_detects_dbms_utility(by_label):
    assert "dbms_utility" in _hit_ids(by_label, "archive_old_orders")


def test_archive_proc_detects_oracle_func(by_label):
    # ADD_MONTHS is Oracle-specific
    assert "oracle_func" in _hit_ids(by_label, "archive_old_orders")


def test_archive_proc_complexity_is_medium(by_label):
    assert by_label["archive_old_orders"].complexity == ComplexityLevel.MEDIUM


def test_archive_proc_score_is_positive(by_label):
    assert by_label["archive_old_orders"].raw_score >= 3


# ── fulfill_order (has CONNECT BY) ───────────────────────────────────────────

def test_fulfill_order_detects_connect_by(by_label):
    assert "connect_by" in _hit_ids(by_label, "pkg_order_mgmt.fulfill_order")


def test_fulfill_order_detects_raise_app_error(by_label):
    assert "raise_app_error" in _hit_ids(by_label, "pkg_order_mgmt.fulfill_order")


def test_fulfill_order_complexity_is_medium_or_high(by_label):
    ms = by_label["pkg_order_mgmt.fulfill_order"]
    assert ms.complexity in (ComplexityLevel.MEDIUM, ComplexityLevel.HIGH)


# ── create_order (sequence + DBMS_OUTPUT) ────────────────────────────────────

def test_create_order_detects_sequence_nextval(by_label):
    assert "sequence_nextval" in _hit_ids(by_label, "pkg_order_mgmt.create_order")


def test_create_order_detects_dbms_output(by_label):
    assert "dbms_output" in _hit_ids(by_label, "pkg_order_mgmt.create_order")


def test_create_order_detects_raise_app_error(by_label):
    assert "raise_app_error" in _hit_ids(by_label, "pkg_order_mgmt.create_order")


def test_create_order_detects_percent_type(by_label):
    assert "percent_type" in _hit_ids(by_label, "pkg_order_mgmt.create_order")


# ── trg_orders_audit (trigger predicates + sequence + sys_context) ────────────

def test_trigger_detects_sequence_nextval(by_label):
    assert "sequence_nextval" in _hit_ids(by_label, "trg_orders_audit")


def test_trigger_detects_sys_context(by_label):
    assert "sys_context" in _hit_ids(by_label, "trg_orders_audit")


def test_trigger_detects_trigger_predicates(by_label):
    assert "trigger_predicates" in _hit_ids(by_label, "trg_orders_audit")


def test_trigger_complexity_is_medium(by_label):
    assert by_label["trg_orders_audit"].complexity == ComplexityLevel.MEDIUM


# ── pkg_order_mgmt spec (PRAGMA EXCEPTION_INIT) ───────────────────────────────

def test_pkg_spec_detects_pragma_exception(by_label):
    assert "pragma_exception" in _hit_ids(by_label, "pkg_order_mgmt")


def test_pkg_spec_detects_package_type(by_label):
    assert "package_type" in _hit_ids(by_label, "pkg_order_mgmt")


def test_pkg_spec_detects_percent_type(by_label):
    assert "percent_type" in _hit_ids(by_label, "pkg_order_mgmt")


# ── get_customer_balance / calc_discount — low complexity ─────────────────────

def test_get_balance_detects_oracle_func(by_label):
    assert "oracle_func" in _hit_ids(by_label, "pkg_order_mgmt.get_customer_balance")


def test_get_balance_complexity_is_low(by_label):
    assert by_label["pkg_order_mgmt.get_customer_balance"].complexity == ComplexityLevel.LOW


def test_calc_discount_complexity_is_low(by_label):
    assert by_label["pkg_order_mgmt.calc_discount"].complexity == ComplexityLevel.LOW


# ── Rollup ────────────────────────────────────────────────────────────────────

def test_rollup_totals_match(scorecard):
    r = scorecard.rollup
    assert r.total_scored == len(scorecard.scores)
    assert sum(r.by_complexity.values()) == r.total_scored


def test_rollup_pct_sums_to_100(scorecard):
    total_pct = sum(scorecard.rollup.by_complexity_pct.values())
    assert abs(total_pct - 100.0) < 1.0  # floating point tolerance


def test_rollup_has_low_objects(scorecard):
    assert scorecard.rollup.by_complexity.get("low", 0) > 0


def test_rollup_has_medium_objects(scorecard):
    assert scorecard.rollup.by_complexity.get("medium", 0) > 0


def test_rollup_top_constructs_nonempty(scorecard):
    assert len(scorecard.rollup.top_constructs) > 0


def test_rollup_hotspots_nonempty(scorecard):
    assert len(scorecard.rollup.hotspots) > 0


def test_package_body_container_not_scored(scorecard):
    # No top-level PACKAGE_BODY object should appear in scores
    # (sub-objects are typed PROCEDURE/FUNCTION, not package_body)
    for lbl, ms in scorecard.scores.items():
        if ms.object_type == "package_body":
            assert ms.parent_package is not None, (
                f"Top-level package body {lbl!r} must not appear in scorecard"
            )


# ── SQLite persistence ────────────────────────────────────────────────────────

def test_scorecard_persists_to_sqlite(scorecard):
    import tempfile
    from pathlib import Path
    from pls_archeology.parser.store import load_scorecard_from_db, persist_scorecard

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)
    try:
        persist_scorecard(scorecard, db_path)
        rows = load_scorecard_from_db(db_path)
        assert len(rows) == len(scorecard.scores)
        labels = {r["object_label"] for r in rows}
        assert "archive_old_orders" in labels
        assert "trg_orders_audit" in labels
    finally:
        db_path.unlink(missing_ok=True)
