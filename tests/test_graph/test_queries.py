"""Tests for graph query helpers."""

import pytest
from pls_archeology.parser.extractor import extract_inventory
from pls_archeology.graph.builder import build_graph
from pls_archeology.graph.queries import (
    callers_of,
    callees_of,
    tables_touched_by,
    downstream_of,
    upstream_of,
)


@pytest.fixture(scope="module")
def graph(fixtures_dir):
    return build_graph(extract_inventory(fixtures_dir))


# ── callers_of ────────────────────────────────────────────────────────────────

def test_callers_of_archive_includes_fulfill(graph):
    callers = callers_of(graph, "archive_old_orders")
    caller_suffixes = {c.split(".")[-1].upper() for c in callers}
    assert "FULFILL_ORDER" in caller_suffixes


def test_callers_of_get_balance_includes_create_order(graph):
    callers = callers_of(graph, "get_customer_balance")
    caller_suffixes = {c.split(".")[-1].upper() for c in callers}
    assert "CREATE_ORDER" in caller_suffixes


def test_callers_of_unknown_returns_empty(graph):
    assert callers_of(graph, "nonexistent_proc_xyz") == []


# ── callees_of ────────────────────────────────────────────────────────────────

def test_callees_of_fulfill_includes_archive(graph):
    callees = callees_of(graph, "fulfill_order")
    callee_suffixes = {c.split(".")[-1].upper() for c in callees}
    assert "ARCHIVE_OLD_ORDERS" in callee_suffixes


def test_callees_of_create_order_includes_get_balance(graph):
    callees = callees_of(graph, "create_order")
    callee_suffixes = {c.split(".")[-1].upper() for c in callees}
    assert "GET_CUSTOMER_BALANCE" in callee_suffixes


def test_callees_of_create_order_includes_calc_discount(graph):
    callees = callees_of(graph, "create_order")
    callee_suffixes = {c.split(".")[-1].upper() for c in callees}
    assert "CALC_DISCOUNT" in callee_suffixes


# ── tables_touched_by ────────────────────────────────────────────────────────

def test_create_order_reads_customers(graph):
    touched = tables_touched_by(graph, "create_order")
    reads = {t["table"].upper() for t in touched if t["relation"] == "reads"}
    assert "CUSTOMERS" in reads


def test_create_order_writes_orders(graph):
    touched = tables_touched_by(graph, "create_order")
    writes = {t["table"].upper() for t in touched if t["relation"] == "writes"}
    assert "ORDERS" in writes


def test_trigger_writes_audit_log(graph):
    touched = tables_touched_by(graph, "trg_orders_audit")
    writes = {t["table"].upper() for t in touched if t["relation"] == "writes"}
    assert "AUDIT_LOG" in writes


def test_tables_touched_empty_for_unknown(graph):
    assert tables_touched_by(graph, "no_such_object_xyz") == []


# ── downstream_of ─────────────────────────────────────────────────────────────

def test_downstream_of_fulfill_includes_archive(graph):
    ds = downstream_of(graph, "fulfill_order")
    suffixes = {n.split(".")[-1].upper() for n in ds}
    assert "ARCHIVE_OLD_ORDERS" in suffixes


def test_downstream_of_archive_is_empty(graph):
    # archive_old_orders calls nothing (no further call edges in fixtures)
    ds = downstream_of(graph, "archive_old_orders")
    assert len(ds) == 0


def test_downstream_of_unknown_is_empty(graph):
    assert downstream_of(graph, "nonexistent_xyz") == set()


# ── upstream_of ───────────────────────────────────────────────────────────────

def test_upstream_of_archive_includes_fulfill(graph):
    up = upstream_of(graph, "archive_old_orders")
    suffixes = {n.split(".")[-1].upper() for n in up}
    assert "FULFILL_ORDER" in suffixes
