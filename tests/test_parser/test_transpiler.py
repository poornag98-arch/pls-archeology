"""
Transpilation tests — every injected Oracle construct in the fixtures
must appear in the gap list, and known-portable SQL must show a before/after.
"""

import pytest
from pls_archeology.parser.extractor import extract_inventory
from pls_archeology.parser.transpiler import transpile_inventory


@pytest.fixture(scope="module")
def inventory(fixtures_dir):
    return extract_inventory(fixtures_dir)


@pytest.fixture(scope="module")
def transpilations(inventory):
    return transpile_inventory(inventory)


def _gap_ids(transpilations, label: str) -> set[str]:
    ot = transpilations.get(label)
    assert ot is not None, f"No transpilation for {label!r}. Keys: {list(transpilations)}"
    return {g.construct_id for g in ot.gaps}


# ── get_customer_balance: NVL → COALESCE (the main before/after) ──────────────

def test_get_balance_has_transpiled_statement(transpilations):
    ot = transpilations["pkg_order_mgmt.get_customer_balance"]
    assert ot.transpiled, "Expected at least one statement where Oracle SQL changed"


def test_get_balance_nvl_becomes_coalesce(transpilations):
    ot = transpilations["pkg_order_mgmt.get_customer_balance"]
    changed = [r for r in ot.transpiled if "NVL" in r.original_sql.upper()]
    assert changed, "NVL→COALESCE conversion not found in transpiled statements"
    for r in changed:
        assert "COALESCE" in r.postgres_sql.upper(), (
            f"Expected COALESCE in: {r.postgres_sql}"
        )
        assert r.changed is True


def test_get_balance_before_and_after_differ(transpilations):
    ot = transpilations["pkg_order_mgmt.get_customer_balance"]
    for r in ot.transpiled:
        assert r.original_sql.strip() != r.postgres_sql.strip(), (
            "changed=True but original == postgres"
        )


# ── fulfill_order: CONNECT BY reported as non-transpilable ────────────────────

def test_fulfill_order_connect_by_in_gap_list(transpilations):
    assert "connect_by" in _gap_ids(transpilations, "pkg_order_mgmt.fulfill_order"), (
        "CONNECT BY must be in the gap list for fulfill_order"
    )


def test_fulfill_order_raise_app_error_gap(transpilations):
    assert "raise_app_error" in _gap_ids(transpilations, "pkg_order_mgmt.fulfill_order")


# ── archive_old_orders: ROWNUM gap + transpiled INSERT/DELETE ─────────────────

def test_archive_proc_rownum_gap(transpilations):
    assert "rownum" in _gap_ids(transpilations, "archive_old_orders"), (
        "ROWNUM must be in the gap list for archive_old_orders"
    )


def test_archive_proc_dbms_output_gap(transpilations):
    assert "dbms_output" in _gap_ids(transpilations, "archive_old_orders")


def test_archive_proc_dbms_utility_gap(transpilations):
    assert "dbms_utility" in _gap_ids(transpilations, "archive_old_orders")


def test_archive_proc_statements_attempted(transpilations):
    ot = transpilations["archive_old_orders"]
    assert ot.statements_attempted > 0, "No SQL statements extracted from archive_old_orders"


# ── trg_orders_audit: SYS_CONTEXT + trigger predicates as gaps ───────────────

def test_trigger_sys_context_gap(transpilations):
    assert "sys_context" in _gap_ids(transpilations, "trg_orders_audit"), (
        "SYS_CONTEXT must be in the gap list for the trigger"
    )


def test_trigger_predicates_gap(transpilations):
    assert "trigger_predicates" in _gap_ids(transpilations, "trg_orders_audit"), (
        "INSERTING/UPDATING/DELETING predicates must be in the gap list"
    )


def test_trigger_sequence_gap(transpilations):
    assert "sequence_nextval" in _gap_ids(transpilations, "trg_orders_audit")


# ── create_order: sequence + DBMS_OUTPUT + RAISE_APPLICATION_ERROR gaps ───────

def test_create_order_sequence_gap(transpilations):
    assert "sequence_nextval" in _gap_ids(transpilations, "pkg_order_mgmt.create_order")


def test_create_order_raise_app_error_gap(transpilations):
    assert "raise_app_error" in _gap_ids(transpilations, "pkg_order_mgmt.create_order")


def test_create_order_dbms_output_gap(transpilations):
    assert "dbms_output" in _gap_ids(transpilations, "pkg_order_mgmt.create_order")


# ── pkg_order_mgmt spec: package structure + pragma exception gap ─────────────

def test_pkg_spec_package_structure_gap(transpilations):
    assert "package_structure" in _gap_ids(transpilations, "pkg_order_mgmt")


def test_pkg_spec_pragma_exception_gap(transpilations):
    assert "pragma_exception" in _gap_ids(transpilations, "pkg_order_mgmt")


# ── calc_discount: no Oracle SQL constructs → no gaps beyond %TYPE ────────────

def test_calc_discount_no_dangerous_gaps(transpilations):
    dangerous = {
        "connect_by", "rownum", "dbms_output", "dbms_utility",
        "sequence_nextval", "sys_context", "trigger_predicates",
    }
    found = _gap_ids(transpilations, "pkg_order_mgmt.calc_discount") & dangerous
    assert not found, f"Unexpected gaps in calc_discount: {found}"


# ── Inventory-level ───────────────────────────────────────────────────────────

def test_all_objects_transpiled(transpilations, inventory):
    non_body = [
        o for o in inventory.objects
        if not (o.object_type.value == "package_body" and o.parent_package is None)
    ]
    assert len(transpilations) == len(non_body)


def test_no_transpilation_crashes(transpilations):
    # Verifies that every object was processed without an unhandled exception
    for label, ot in transpilations.items():
        assert isinstance(ot.gaps, list)
        assert isinstance(ot.transpiled, list)


def test_at_least_one_object_has_transpiled_sql(transpilations):
    any_changed = any(ot.transpiled for ot in transpilations.values())
    assert any_changed, "Expected at least one object with transpilable SQL"


def test_gap_reasons_are_non_empty(transpilations):
    for label, ot in transpilations.items():
        for gap in ot.gaps:
            assert gap.reason, f"{label}.{gap.construct_id} has empty reason"
