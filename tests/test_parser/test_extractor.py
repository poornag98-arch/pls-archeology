"""End-to-end extraction tests against the fixture directory."""

import pytest
from pls_archeology.parser.extractor import extract_inventory
from pls_archeology.parser.models import ObjectType, ParameterDirection, TableAccess


@pytest.fixture(scope="module")
def inventory(fixtures_dir):
    return extract_inventory(fixtures_dir)


@pytest.fixture(scope="module")
def by_name(inventory):
    """Index: upper(name) → list of PlsqlObject (multiple objects can share a name)."""
    idx: dict[str, list] = {}
    for obj in inventory.objects:
        idx.setdefault(obj.name.upper(), []).append(obj)
    return idx


# ── Object presence ──────────────────────────────────────────────────────────

def test_archive_old_orders_found(by_name):
    assert "ARCHIVE_OLD_ORDERS" in by_name


def test_pkg_order_mgmt_spec_found(by_name):
    specs = [o for o in by_name.get("PKG_ORDER_MGMT", []) if o.object_type == ObjectType.PACKAGE]
    assert specs, "package spec not found"


def test_pkg_order_mgmt_body_found(by_name):
    bodies = [o for o in by_name.get("PKG_ORDER_MGMT", []) if o.object_type == ObjectType.PACKAGE_BODY]
    assert bodies, "package body not found"


def test_trigger_found(by_name):
    assert "TRG_ORDERS_AUDIT" in by_name
    assert by_name["TRG_ORDERS_AUDIT"][0].object_type == ObjectType.TRIGGER


def test_subobjects_found(by_name):
    for name in ("GET_CUSTOMER_BALANCE", "CALC_DISCOUNT", "CREATE_ORDER", "FULFILL_ORDER"):
        assert name in by_name, f"{name} not found in inventory"


def test_subobjects_have_parent_package(by_name):
    for name in ("GET_CUSTOMER_BALANCE", "CALC_DISCOUNT", "CREATE_ORDER", "FULFILL_ORDER"):
        for obj in by_name[name]:
            assert obj.parent_package is not None
            assert obj.parent_package.upper() == "PKG_ORDER_MGMT"


# ── Parameters ───────────────────────────────────────────────────────────────

def test_create_order_has_in_param(by_name):
    obj = by_name["CREATE_ORDER"][0]
    directions = {p.name.upper(): p.direction for p in obj.parameters}
    assert "P_CUSTOMER_ID" in directions
    assert directions["P_CUSTOMER_ID"] == ParameterDirection.IN


def test_create_order_has_out_param(by_name):
    obj = by_name["CREATE_ORDER"][0]
    directions = {p.name.upper(): p.direction for p in obj.parameters}
    assert "P_ORDER_ID" in directions
    assert directions["P_ORDER_ID"] == ParameterDirection.OUT


def test_get_customer_balance_is_function(by_name):
    obj = by_name["GET_CUSTOMER_BALANCE"][0]
    assert obj.object_type == ObjectType.FUNCTION
    assert obj.return_type is not None


# ── Table references ─────────────────────────────────────────────────────────

def _table_access(obj, table_name: str) -> TableAccess | None:
    for ref in obj.table_refs:
        if ref.table_name.upper() == table_name.upper():
            return ref.access
    return None


def test_get_customer_balance_reads_orders(by_name):
    obj = by_name["GET_CUSTOMER_BALANCE"][0]
    acc = _table_access(obj, "ORDERS")
    assert acc in (TableAccess.READ, TableAccess.READ_WRITE)


def test_create_order_reads_customers(by_name):
    obj = by_name["CREATE_ORDER"][0]
    acc = _table_access(obj, "CUSTOMERS")
    assert acc in (TableAccess.READ, TableAccess.READ_WRITE)


def test_create_order_writes_orders(by_name):
    obj = by_name["CREATE_ORDER"][0]
    acc = _table_access(obj, "ORDERS")
    assert acc in (TableAccess.WRITE, TableAccess.READ_WRITE)


def test_archive_proc_writes_orders_archive(by_name):
    obj = by_name["ARCHIVE_OLD_ORDERS"][0]
    acc = _table_access(obj, "ORDERS_ARCHIVE")
    assert acc in (TableAccess.WRITE, TableAccess.READ_WRITE)


def test_trigger_writes_audit_log(by_name):
    obj = by_name["TRG_ORDERS_AUDIT"][0]
    acc = _table_access(obj, "AUDIT_LOG")
    assert acc in (TableAccess.WRITE, TableAccess.READ_WRITE)


# ── Call edges ───────────────────────────────────────────────────────────────

def _callee_names(obj) -> set[str]:
    return {e.callee_name.upper() for e in obj.call_edges}


def test_fulfill_order_calls_archive(by_name):
    obj = by_name["FULFILL_ORDER"][0]
    assert "ARCHIVE_OLD_ORDERS" in _callee_names(obj)


def test_create_order_calls_get_balance(by_name):
    obj = by_name["CREATE_ORDER"][0]
    assert "GET_CUSTOMER_BALANCE" in _callee_names(obj)


def test_create_order_calls_calc_discount(by_name):
    obj = by_name["CREATE_ORDER"][0]
    assert "CALC_DISCOUNT" in _callee_names(obj)


# ── Oracle flags ─────────────────────────────────────────────────────────────

def test_archive_proc_flags(by_name):
    obj = by_name["ARCHIVE_OLD_ORDERS"][0]
    assert "rownum" in obj.oracle_flags
    assert "dbms_output" in obj.oracle_flags
    assert "dbms_utility" in obj.oracle_flags


def test_pkg_body_flags_connect_by(by_name):
    obj = by_name["FULFILL_ORDER"][0]
    assert "connect_by" in obj.oracle_flags


def test_create_order_flags_nextval(by_name):
    obj = by_name["CREATE_ORDER"][0]
    assert "sequence_nextval" in obj.oracle_flags


def test_trigger_flags(by_name):
    obj = by_name["TRG_ORDERS_AUDIT"][0]
    assert "sequence_nextval" in obj.oracle_flags
    assert "sys_context" in obj.oracle_flags


def test_pkg_spec_has_pragma_flag(by_name):
    specs = [o for o in by_name["PKG_ORDER_MGMT"] if o.object_type == ObjectType.PACKAGE]
    assert specs
    assert "pragma" in specs[0].oracle_flags
