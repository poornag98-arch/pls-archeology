"""End-to-end analysis tests using the mock client."""

import pytest
from pls_archeology.analysis.analyzer import analyze_inventory
from pls_archeology.analysis.client import MockLLMClient
from pls_archeology.analysis.models import AnalysisError


@pytest.fixture(scope="module")
def run(inventory, graph, mock_client):
    return analyze_inventory(inventory, graph, mock_client, model_used="mock")


@pytest.fixture(scope="module")
def run_with_hallucination(inventory, graph, mock_client_with_hallucination):
    return analyze_inventory(inventory, graph, mock_client_with_hallucination, model_used="mock")


# ── coverage ──────────────────────────────────────────────────────────────────

def test_all_objects_analyzed_or_errored(run, inventory):
    total = len(run.results) + len(run.errors)
    # We skip PACKAGE_BODY top-level, so count non-body objects
    non_body = [o for o in inventory.objects if o.object_type.value != "package_body"]
    assert total == len(non_body)


def test_no_errors_with_mock_client(run):
    assert run.errors == {}, f"Unexpected errors: {run.errors}"


def test_results_keyed_by_label(run):
    assert "archive_old_orders" in run.results
    assert "pkg_order_mgmt.create_order" in run.results
    assert "pkg_order_mgmt.fulfill_order" in run.results
    assert "trg_orders_audit" in run.results


# ── content ───────────────────────────────────────────────────────────────────

def test_purpose_is_non_empty(run):
    for key, analysis in run.results.items():
        assert analysis.purpose, f"Empty purpose for {key}"


def test_logic_summary_is_list(run):
    for key, analysis in run.results.items():
        assert isinstance(analysis.logic_summary, list)
        assert len(analysis.logic_summary) > 0, f"Empty logic_summary for {key}"


def test_migration_risks_present_for_archive(run):
    analysis = run.results["archive_old_orders"]
    assert analysis.migration_risk_flags


def test_archive_tables_touched(run):
    analysis = run.results["archive_old_orders"]
    names = {t.table_name.upper() for t in analysis.tables_touched}
    assert "ORDERS" in names


# ── hallucination cross-check ─────────────────────────────────────────────────

def test_no_hallucinations_with_honest_mock(run):
    for key, analysis in run.results.items():
        assert analysis.hallucinated_tables == [], (
            f"{key} reported hallucinated tables: {analysis.hallucinated_tables}"
        )


def test_hallucinated_table_flagged(run_with_hallucination):
    analysis = run_with_hallucination.results["pkg_order_mgmt.fulfill_order"]
    assert "FAKE_TABLE" in analysis.hallucinated_tables


def test_hallucinated_table_not_in_real_tables(run_with_hallucination, inventory):
    analysis = run_with_hallucination.results["pkg_order_mgmt.fulfill_order"]
    obj = next(o for o in inventory.objects if o.name == "fulfill_order")
    real_tables = {r.table_name.upper() for r in obj.table_refs}
    for fake in analysis.hallucinated_tables:
        assert fake not in real_tables, f"{fake} was in real tables — not a hallucination"


# ── error path ────────────────────────────────────────────────────────────────

def test_always_fail_client_raises(inventory, graph):
    client = MockLLMClient(always_fail={"archive_old_orders"})
    with pytest.raises(AnalysisError):
        from pls_archeology.analysis.analyzer import analyze_object
        obj = next(o for o in inventory.objects if o.name == "archive_old_orders")
        analyze_object(obj, inventory, graph, client)


def test_inject_bad_json_retry_succeeds(inventory, graph):
    from pls_archeology.analysis.client import MockLLMClient as M
    from tests.test_analysis.conftest import CANNED
    client = M(responses=CANNED, inject_bad_json={"archive_old_orders"})
    from pls_archeology.analysis.analyzer import analyze_object
    obj = next(o for o in inventory.objects if o.name == "archive_old_orders")
    result = analyze_object(obj, inventory, graph, client)
    assert result.purpose
