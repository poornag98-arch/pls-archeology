"""Shared fixtures for the analysis test layer."""

import json
import pytest

from pls_archeology.analysis.client import MockLLMClient
from pls_archeology.graph.builder import build_graph
from pls_archeology.parser.extractor import extract_inventory

# ── Canned LLM responses keyed by object label ───────────────────────────────

CANNED: dict[str, str] = {
    "archive_old_orders": json.dumps({
        "purpose": "Batch-archives COMPLETED orders older than p_months into ORDERS_ARCHIVE and deletes them from ORDERS and ORDER_ITEMS.",
        "inputs": ["p_months IN NUMBER (default 12)", "p_batch_size IN NUMBER (default 500)"],
        "outputs": ["None — prints row count via DBMS_OUTPUT"],
        "side_effects": ["Inserts into ORDERS_ARCHIVE", "Deletes from ORDER_ITEMS", "Deletes from ORDERS", "COMMIT on success", "ROLLBACK on error"],
        "tables_touched": [
            {"table_name": "ORDERS", "access": "read_write"},
            {"table_name": "ORDER_ITEMS", "access": "write"},
            {"table_name": "ORDERS_ARCHIVE", "access": "write"},
        ],
        "logic_summary": [
            "1. Compute cutoff date as SYSDATE minus p_months.",
            "2. Open cursor bounded by ROWNUM <= p_batch_size.",
            "3. For each row insert into ORDERS_ARCHIVE.",
            "4. Delete ORDER_ITEMS and ORDERS rows.",
            "5. COMMIT; on error ROLLBACK and re-raise.",
        ],
        "migration_risk_flags": [
            "ROWNUM — replace with FETCH FIRST n ROWS ONLY in PostgreSQL.",
            "DBMS_OUTPUT.PUT_LINE — replace with RAISE NOTICE.",
            "DBMS_UTILITY.FORMAT_ERROR_STACK — replace with GET STACKED DIAGNOSTICS.",
        ],
        "candidate_tests": [
            "Test COMPLETED orders older than cutoff are archived.",
            "Test batch size cap is respected.",
            "Test error causes full ROLLBACK.",
        ],
    }),

    "pkg_order_mgmt": json.dumps({
        "purpose": "Package specification declaring the public interface for order lifecycle management.",
        "inputs": [],
        "outputs": [],
        "side_effects": [],
        "tables_touched": [],
        "logic_summary": [
            "1. Declares MAX_LINE_ITEMS and FREE_SHIP_THRESHOLD constants.",
            "2. Maps e_credit_exceeded to -20100 and e_out_of_stock to -20101 via PRAGMA EXCEPTION_INIT.",
            "3. Declares four public subprogram signatures.",
        ],
        "migration_risk_flags": [
            "PRAGMA EXCEPTION_INIT — map to named PostgreSQL exceptions or SQLSTATE codes.",
            "Package structure has no direct PostgreSQL equivalent — expose as standalone functions.",
        ],
        "candidate_tests": ["Test that -20100 is raised for credit-exceeded scenarios."],
    }),

    "pkg_order_mgmt.get_customer_balance": json.dumps({
        "purpose": "Returns the total of all non-cancelled, non-archived order amounts for a customer.",
        "inputs": ["p_customer_id IN customers.customer_id%TYPE"],
        "outputs": ["NUMBER: sum of open order totals; 0 if none"],
        "side_effects": [],
        "tables_touched": [{"table_name": "ORDERS", "access": "read"}],
        "logic_summary": [
            "1. SELECT NVL(SUM(total_amount), 0) FROM ORDERS filtered by customer_id and status.",
            "2. Return the result.",
        ],
        "migration_risk_flags": [
            "NVL() — replace with COALESCE() in PostgreSQL.",
            "%TYPE anchoring — remove Oracle syntax; use explicit types.",
        ],
        "candidate_tests": [
            "Test customer with open orders returns correct sum.",
            "Test CANCELLED orders are excluded.",
            "Test customer with no orders returns 0.",
        ],
    }),

    "pkg_order_mgmt.calc_discount": json.dumps({
        "purpose": "Returns a discount rate (0.0–0.20) based on the customer's pricing tier.",
        "inputs": ["p_amount IN NUMBER", "p_tier IN customers.tier%TYPE"],
        "outputs": ["NUMBER: 0.20 GOLD, 0.10 SILVER, 0.05 BRONZE, 0.00 otherwise"],
        "side_effects": [],
        "tables_touched": [],
        "logic_summary": [
            "1. CASE on p_tier.",
            "2. Return fixed rate per tier; 0.00 for unknown tiers.",
        ],
        "migration_risk_flags": [
            "p_amount is accepted but unused — review before migration.",
            "Pure function with no dependencies — trivially migratable.",
        ],
        "candidate_tests": [
            "Test GOLD → 0.20.", "Test SILVER → 0.10.", "Test unknown → 0.00.",
        ],
    }),

    "pkg_order_mgmt.create_order": json.dumps({
        "purpose": "Creates a new OPEN order for a customer after verifying credit availability and applying a tier-based discount.",
        "inputs": ["p_customer_id IN customers.customer_id%TYPE"],
        "outputs": ["p_order_id OUT orders.order_id%TYPE"],
        "side_effects": ["Reads CUSTOMERS", "Calls get_customer_balance", "Consumes ORDERS_SEQ.NEXTVAL", "Inserts into ORDERS"],
        "tables_touched": [
            {"table_name": "CUSTOMERS", "access": "read"},
            {"table_name": "ORDERS", "access": "write"},
        ],
        "logic_summary": [
            "1. Query CUSTOMERS for credit_limit and tier.",
            "2. Call get_customer_balance; call calc_discount.",
            "3. Raise -20100 if balance >= credit_limit.",
            "4. Get next ORDERS_SEQ value.",
            "5. INSERT into ORDERS; return new ID.",
        ],
        "migration_risk_flags": [
            "ORDERS_SEQ.NEXTVAL — replace with a PostgreSQL SEQUENCE or GENERATED ALWAYS AS IDENTITY.",
            "RAISE_APPLICATION_ERROR(-20100) — translate to RAISE EXCEPTION with SQLSTATE.",
            "%TYPE anchoring — remove Oracle syntax.",
        ],
        "candidate_tests": [
            "Test valid customer with credit gets a new order ID.",
            "Test credit-exceeded raises -20100.",
            "Test nonexistent customer raises -20099.",
        ],
    }),

    "pkg_order_mgmt.fulfill_order": json.dumps({
        "purpose": "Marks an OPEN order as FULFILLED and triggers archiving if the completed-order backlog exceeds 1000.",
        "inputs": ["p_order_id IN orders.order_id%TYPE"],
        "outputs": ["None"],
        "side_effects": ["Reads ORDER_ITEMS", "Updates ORDERS", "Reads ORDERS (backlog count)", "Conditionally calls archive_old_orders", "COMMIT"],
        "tables_touched": [
            {"table_name": "ORDER_ITEMS", "access": "read"},
            {"table_name": "ORDERS", "access": "read_write"},
        ],
        "logic_summary": [
            "1. Count ORDER_ITEMS for the order; raise -20102 if zero.",
            "2. UPDATE ORDERS set status=FULFILLED.",
            "3. Count completed orders as backlog.",
            "4. If backlog > 1000 call archive_old_orders(p_months=>6).",
            "5. COMMIT; on error ROLLBACK and re-raise.",
        ],
        "migration_risk_flags": [
            "CONNECT BY LEVEL cursor declared but unused — remove or replace with generate_series().",
            "SYSDATE — replace with CURRENT_TIMESTAMP.",
            "Implicit side-effect: calls archive_old_orders automatically — make explicit at app layer.",
        ],
        "candidate_tests": [
            "Test order with items is marked FULFILLED.",
            "Test order with no items raises -20102.",
            "Test archive triggered when backlog > 1000.",
        ],
    }),

    "trg_orders_audit": json.dumps({
        "purpose": "Appends one audit row to AUDIT_LOG per DML operation on ORDERS, capturing the operation type, record ID, old/new status, and session user.",
        "inputs": [":NEW — new row values", ":OLD — old row values"],
        "outputs": ["None (trigger)"],
        "side_effects": ["Consumes AUDIT_LOG_SEQ.NEXTVAL", "Inserts into AUDIT_LOG"],
        "tables_touched": [{"table_name": "AUDIT_LOG", "access": "write"}],
        "logic_summary": [
            "1. Determine operation using INSERTING/UPDATING/DELETING predicates.",
            "2. Get next AUDIT_LOG_SEQ value.",
            "3. Insert audit row with operation, record ID, statuses, session user, SYSDATE.",
            "4. Swallow all exceptions to prevent audit failure rolling back business transaction.",
        ],
        "migration_risk_flags": [
            "AUDIT_LOG_SEQ.NEXTVAL — replace with PostgreSQL SEQUENCE or GENERATED ALWAYS AS IDENTITY.",
            "SYS_CONTEXT('USERENV','SESSION_USER') — replace with SESSION_USER in PostgreSQL.",
            "INSERTING/UPDATING/DELETING predicates — use TG_OP in PostgreSQL triggers.",
        ],
        "candidate_tests": [
            "Test INSERT on ORDERS creates AUDIT_LOG row with operation=INSERT.",
            "Test UPDATE creates row capturing old and new status.",
            "Test audit failure does not roll back business transaction.",
        ],
    }),
}


@pytest.fixture(scope="module")
def mock_client():
    return MockLLMClient(responses=CANNED)


@pytest.fixture(scope="module")
def mock_client_with_hallucination():
    """Client that injects a fake table name for fulfill_order."""
    responses = dict(CANNED)
    import json as _json
    data = _json.loads(responses["pkg_order_mgmt.fulfill_order"])
    data["tables_touched"].append({"table_name": "FAKE_TABLE", "access": "read"})
    responses["pkg_order_mgmt.fulfill_order"] = _json.dumps(data)
    return MockLLMClient(responses=responses)


@pytest.fixture(scope="module")
def inventory(fixtures_dir):
    return extract_inventory(fixtures_dir)


@pytest.fixture(scope="module")
def graph(inventory):
    return build_graph(inventory)
