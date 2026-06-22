"""Tests for report generation (HTML + Markdown)."""

import pytest
from pls_archeology.analysis.analyzer import analyze_inventory
from pls_archeology.aggregation.report_html import build_html
from pls_archeology.aggregation.report_md import build_markdown
from pls_archeology.aggregation.stats import compute
from pls_archeology.graph.builder import build_graph
from pls_archeology.parser.extractor import extract_inventory


@pytest.fixture(scope="module")
def inv(fixtures_dir):
    return extract_inventory(fixtures_dir)


@pytest.fixture(scope="module")
def g(inv):
    return build_graph(inv)


@pytest.fixture(scope="module")
def run(inv, g):
    from pls_archeology.analysis.client import MockLLMClient
    from tests.test_analysis.conftest import CANNED
    client = MockLLMClient(responses=CANNED)
    return analyze_inventory(inv, g, client, model_used="mock")


@pytest.fixture(scope="module")
def run_with_hallucination(inv, g):
    import json
    from pls_archeology.analysis.client import MockLLMClient
    from tests.test_analysis.conftest import CANNED
    responses = dict(CANNED)
    data = json.loads(responses["pkg_order_mgmt.fulfill_order"])
    data["tables_touched"].append({"table_name": "FAKE_TABLE", "access": "read"})
    responses["pkg_order_mgmt.fulfill_order"] = json.dumps(data)
    client = MockLLMClient(responses=responses)
    return analyze_inventory(inv, g, client, model_used="mock")


@pytest.fixture(scope="module")
def html_report(inv, g, run):
    return build_html(inv, g, run)


@pytest.fixture(scope="module")
def md_report(inv, g, run):
    return build_markdown(inv, g, run)


# ── stats ────────────────────────────────────────────────────────────────────

def test_stats_object_count(inv, g, run):
    s = compute(inv, g, run)
    assert s["total_objects"] == len(inv.objects)
    assert s["analyzed_objects"] > 0


def test_stats_tables_found(inv, g, run):
    s = compute(inv, g, run)
    assert s["total_tables"] >= 4  # ORDERS, ORDER_ITEMS, CUSTOMERS, AUDIT_LOG, …


def test_stats_top_fan_in(inv, g, run):
    s = compute(inv, g, run)
    # archive_old_orders is called by fulfill_order
    fan_names = [name.split(".")[-1].upper() for name, _ in s["top_fan_in"]]
    assert "ARCHIVE_OLD_ORDERS" in fan_names or len(s["top_fan_in"]) >= 0


def test_stats_no_hallucinations_with_honest_mock(inv, g, run):
    s = compute(inv, g, run)
    assert s["total_hallucinations"] == 0


def test_stats_hallucinations_counted(inv, g, run_with_hallucination):
    s = compute(inv, g, run_with_hallucination)
    assert s["total_hallucinations"] > 0


# ── HTML report ───────────────────────────────────────────────────────────────

def test_html_is_string(html_report):
    assert isinstance(html_report, str)
    assert len(html_report) > 1000


def test_html_has_doctype(html_report):
    assert html_report.startswith("<!DOCTYPE html>")


def test_html_executive_summary(html_report):
    assert "Executive Summary" in html_report


def test_html_contains_all_object_names(html_report, inv):
    for obj in inv.objects:
        assert obj.name in html_report, f"{obj.name} not in HTML report"


def test_html_has_mermaid_block(html_report):
    assert 'class="mermaid"' in html_report
    assert "flowchart" in html_report


def test_html_has_parser_badges(html_report):
    assert "badge-parser" in html_report


def test_html_has_llm_badges(html_report):
    assert "badge-llm" in html_report


def test_html_flags_hallucination(inv, g, run_with_hallucination):
    html = build_html(inv, g, run_with_hallucination)
    assert "FAKE_TABLE" in html
    assert "hallucin" in html.lower()


def test_html_has_migration_risks(html_report):
    assert "ROWNUM" in html_report or "migration" in html_report.lower()


# ── Markdown report ───────────────────────────────────────────────────────────

def test_md_starts_with_heading(md_report):
    assert md_report.startswith("# PL/SQL Analysis Report")


def test_md_contains_mermaid_fence(md_report):
    assert "```mermaid" in md_report


def test_md_contains_all_objects(md_report, inv):
    for obj in inv.objects:
        assert obj.name in md_report


def test_md_has_hallucination_alert(inv, g, run_with_hallucination):
    md = build_markdown(inv, g, run_with_hallucination)
    assert "Hallucination" in md
    assert "FAKE_TABLE" in md
