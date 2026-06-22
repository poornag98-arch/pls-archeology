"""Tests for the file splitter."""

import pytest
from pls_archeology.parser.splitter import split_file


def test_standalone_proc_yields_one_block(sql_archive_proc, fixtures_dir):
    blocks = split_file(fixtures_dir / "archive_old_orders.sql", sql_archive_proc)
    top = [b for b in blocks if b.parent_package is None]
    assert len(top) == 1
    assert top[0].name.upper() == "ARCHIVE_OLD_ORDERS"
    assert top[0].obj_type == "PROCEDURE"


def test_pkg_spec_yields_package_block(sql_pkg_spec, fixtures_dir):
    blocks = split_file(fixtures_dir / "pkg_order_mgmt.pks", sql_pkg_spec)
    assert len(blocks) == 1
    assert blocks[0].obj_type == "PACKAGE"
    assert blocks[0].name.upper() == "PKG_ORDER_MGMT"
    assert blocks[0].parent_package is None


def test_pkg_body_yields_body_plus_subobjects(sql_pkg_body, fixtures_dir):
    blocks = split_file(fixtures_dir / "pkg_order_mgmt.pkb", sql_pkg_body)

    top = [b for b in blocks if b.parent_package is None]
    assert len(top) == 1
    assert top[0].obj_type == "PACKAGE BODY"

    sub = [b for b in blocks if b.parent_package is not None]
    sub_names = {b.name.upper() for b in sub}
    assert {"GET_CUSTOMER_BALANCE", "CALC_DISCOUNT", "CREATE_ORDER", "FULFILL_ORDER"} <= sub_names


def test_subobjects_have_correct_parent(sql_pkg_body, fixtures_dir):
    blocks = split_file(fixtures_dir / "pkg_order_mgmt.pkb", sql_pkg_body)
    for b in blocks:
        if b.parent_package is not None:
            assert b.parent_package.upper() == "PKG_ORDER_MGMT"


def test_trigger_yields_one_block(sql_trigger, fixtures_dir):
    blocks = split_file(fixtures_dir / "trg_orders_audit.sql", sql_trigger)
    assert len(blocks) == 1
    assert blocks[0].obj_type == "TRIGGER"
    assert blocks[0].name.upper() == "TRG_ORDERS_AUDIT"


def test_line_numbers_are_positive(sql_archive_proc, fixtures_dir):
    blocks = split_file(fixtures_dir / "archive_old_orders.sql", sql_archive_proc)
    for b in blocks:
        assert b.start_line >= 1
        assert b.end_line >= b.start_line
