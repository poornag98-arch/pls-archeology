-- pkg_order_mgmt.pks  (package specification)
-- Manages the order lifecycle: creation, discount calculation, fulfilment.
--
-- Oracle-only: PRAGMA EXCEPTION_INIT (lines 14-15), %TYPE anchoring throughout

CREATE OR REPLACE PACKAGE pkg_order_mgmt AS

    MAX_LINE_ITEMS      CONSTANT PLS_INTEGER := 50;
    FREE_SHIP_THRESHOLD CONSTANT NUMBER      := 100;

    e_credit_exceeded EXCEPTION;
    e_out_of_stock    EXCEPTION;
    PRAGMA EXCEPTION_INIT(e_credit_exceeded, -20100);  -- [oracle] PRAGMA
    PRAGMA EXCEPTION_INIT(e_out_of_stock,    -20101);  -- [oracle] PRAGMA

    -- Returns the sum of all non-cancelled, non-archived order totals for a customer.
    FUNCTION get_customer_balance (
        p_customer_id IN customers.customer_id%TYPE
    ) RETURN NUMBER;

    -- Returns the discount rate (0.0–0.20) for an amount + tier combination.
    FUNCTION calc_discount (
        p_amount IN NUMBER,
        p_tier   IN customers.tier%TYPE
    ) RETURN NUMBER;

    -- Creates a new OPEN order header; raises e_credit_exceeded if over limit.
    PROCEDURE create_order (
        p_customer_id IN  customers.customer_id%TYPE,
        p_order_id    OUT orders.order_id%TYPE
    );

    -- Marks an order FULFILLED; triggers archiving when completed backlog > 1000.
    PROCEDURE fulfill_order (
        p_order_id IN orders.order_id%TYPE
    );

END pkg_order_mgmt;
/
