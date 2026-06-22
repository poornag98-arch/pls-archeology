"""
Tests for the PL/pgSQL draft generator and effort estimator.

Acceptance criteria:
- A fixture package object yields a plausible PL/pgSQL draft
- The human-review disclaimer is attached to every draft
- Effort estimates combine static score + gap count correctly
- CONNECT BY (and other known-hard constructs) drive effort up
"""

import pytest
from pls_archeology.parser.extractor import extract_inventory
from pls_archeology.parser.scorecard import build_scorecard
from pls_archeology.parser.transpiler import transpile_inventory
from pls_archeology.graph.builder import build_graph
from pls_archeology.analysis.pg_drafter import (
    DISCLAIMER,
    DraftTarget,
    EffortLevel,
    MockDraftClient,
    MigrationDraft,
    draft_inventory,
    estimate_effort,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def inventory(fixtures_dir):
    return extract_inventory(fixtures_dir)


@pytest.fixture(scope="module")
def graph(inventory):
    return build_graph(inventory)


@pytest.fixture(scope="module")
def scorecard(inventory):
    return build_scorecard(inventory)


@pytest.fixture(scope="module")
def transpilations(inventory):
    return transpile_inventory(inventory)


@pytest.fixture(scope="module")
def drafts(inventory, graph, scorecard, transpilations):
    client = MockDraftClient()
    return draft_inventory(inventory, graph, client, scorecard, transpilations)


# ── Coverage ──────────────────────────────────────────────────────────────────

def test_all_non_body_objects_drafted(drafts, inventory):
    non_body = [
        o for o in inventory.objects
        if not (o.object_type.value == "package_body" and o.parent_package is None)
    ]
    assert len(drafts) == len(non_body)


def test_known_objects_present(drafts):
    for label in (
        "archive_old_orders",
        "pkg_order_mgmt",
        "pkg_order_mgmt.create_order",
        "pkg_order_mgmt.fulfill_order",
        "trg_orders_audit",
    ):
        assert label in drafts, f"{label!r} missing from drafts"


# ── Disclaimer (acceptance criterion) ────────────────────────────────────────

def test_every_draft_has_disclaimer(drafts):
    for label, d in drafts.items():
        assert "DRAFT" in d.draft_code, f"No DRAFT disclaimer in {label!r}"
        assert "human review" in d.draft_code.lower() or "requires human" in d.draft_code.lower(), (
            f"No 'human review' in {label!r}"
        )


def test_disclaimer_field_is_constant(drafts):
    for label, d in drafts.items():
        assert d.disclaimer == DISCLAIMER, f"Wrong disclaimer on {label!r}"


def test_disclaimer_matches_declared_constant(drafts):
    # Checks the module-level constant is the right text
    assert "DRAFT" in DISCLAIMER
    assert "human review" in DISCLAIMER.lower()


# ── Package spec — the acceptance criterion object ────────────────────────────

def test_pkg_spec_draft_is_plausible(drafts):
    d = drafts["pkg_order_mgmt"]
    # Must have some PostgreSQL / migration content
    code_lower = d.draft_code.lower()
    assert (
        "schema" in code_lower
        or "create" in code_lower
        or "function" in code_lower
    ), f"Package spec draft lacks PostgreSQL content: {d.draft_code[:200]}"


def test_pkg_spec_draft_has_notes(drafts):
    d = drafts["pkg_order_mgmt"]
    assert len(d.notes) > 0, "Package spec draft has no notes"


def test_pkg_spec_draft_has_untranslated_items(drafts):
    d = drafts["pkg_order_mgmt"]
    assert len(d.untranslated_items) > 0


# ── PL/pgSQL content checks ───────────────────────────────────────────────────

def test_trigger_draft_has_plpgsql(drafts):
    d = drafts["trg_orders_audit"]
    assert "plpgsql" in d.draft_code.lower() or "$$" in d.draft_code


def test_trigger_draft_addresses_tgop(drafts):
    d = drafts["trg_orders_audit"]
    # Mock client should mention TG_OP (replaces Oracle INSERTING/UPDATING/DELETING)
    assert "TG_OP" in d.draft_code or any("TG_OP" in n for n in d.notes)


def test_procedure_draft_has_plpgsql(drafts):
    d = drafts["archive_old_orders"]
    assert "plpgsql" in d.draft_code.lower() or "$$" in d.draft_code or "LANGUAGE" in d.draft_code


# ── Effort estimation ─────────────────────────────────────────────────────────

def test_effort_trivial_for_calc_discount(scorecard, transpilations):
    ms = scorecard.scores.get("pkg_order_mgmt.calc_discount")
    ot = transpilations.get("pkg_order_mgmt.calc_discount")
    effort = estimate_effort(ms, ot)
    assert effort.level in (EffortLevel.TRIVIAL, EffortLevel.LOW), (
        f"calc_discount should be trivial/low, got {effort.level} "
        f"(score={effort.static_score}, gaps={effort.gap_count})"
    )
    assert effort.person_days != ""
    assert effort.rationale != ""


def test_effort_medium_or_higher_for_create_order(scorecard, transpilations):
    ms = scorecard.scores.get("pkg_order_mgmt.create_order")
    ot = transpilations.get("pkg_order_mgmt.create_order")
    effort = estimate_effort(ms, ot)
    assert effort.level in (EffortLevel.MEDIUM, EffortLevel.HIGH, EffortLevel.VERY_HIGH), (
        f"create_order should be medium+, got {effort.level} "
        f"(score={effort.static_score}, gaps={effort.gap_count})"
    )


def test_effort_medium_or_higher_for_fulfill_order(scorecard, transpilations):
    ms = scorecard.scores.get("pkg_order_mgmt.fulfill_order")
    ot = transpilations.get("pkg_order_mgmt.fulfill_order")
    effort = estimate_effort(ms, ot)
    # CONNECT BY (weight 3) pushes this up
    assert effort.level in (EffortLevel.MEDIUM, EffortLevel.HIGH, EffortLevel.VERY_HIGH)


def test_effort_combined_score_formula(scorecard, transpilations):
    ms = scorecard.scores.get("pkg_order_mgmt.create_order")
    ot = transpilations.get("pkg_order_mgmt.create_order")
    effort = estimate_effort(ms, ot)
    expected = round(effort.static_score + effort.gap_count * 0.5, 1)
    assert abs(effort.combined_score - expected) < 0.01


def test_effort_gap_count_matches_transpiler(transpilations, scorecard):
    for label, ot in transpilations.items():
        ms = scorecard.scores.get(label)
        effort = estimate_effort(ms, ot)
        assert effort.gap_count == len(ot.gaps), (
            f"{label}: effort.gap_count={effort.gap_count} but transpiler has {len(ot.gaps)} gaps"
        )


def test_effort_static_score_matches_scorecard(scorecard, transpilations):
    for label, ms in scorecard.scores.items():
        ot = transpilations.get(label)
        effort = estimate_effort(ms, ot)
        assert effort.static_score == ms.raw_score


def test_all_drafts_have_effort_estimate(drafts):
    for label, d in drafts.items():
        assert d.effort is not None, f"{label!r} has no effort estimate"
        assert d.effort.person_days
        assert d.effort.rationale


def test_effort_zero_score_zero_gaps_is_trivial():
    effort = estimate_effort(None, None)
    assert effort.level == EffortLevel.TRIVIAL
    assert effort.static_score == 0
    assert effort.gap_count == 0


# ── Draft target ──────────────────────────────────────────────────────────────

def test_default_target_is_plpgsql(drafts):
    for d in drafts.values():
        assert d.target == DraftTarget.PLPGSQL


# ── Model completeness ────────────────────────────────────────────────────────

def test_draft_model_has_all_fields(drafts):
    for label, d in drafts.items():
        assert d.object_name
        assert d.object_type
        assert d.draft_code
        assert isinstance(d.notes, list)
        assert isinstance(d.untranslated_items, list)
