-- pkg_order_mgmt.pkb  (package body)
--
-- Cross-object calls : archive_old_orders (standalone procedure, line 88)
-- Tables read        : customers, orders, order_items
-- Tables written     : orders
-- Sequences used     : orders_seq.NEXTVAL (line 63)
-- Oracle-only        : CONNECT BY (line 81), orders_seq.NEXTVAL (line 63),
--                      DBMS_OUTPUT (line 67)

CREATE OR REPLACE PACKAGE BODY pkg_order_mgmt AS

    -- -----------------------------------------------------------------------
    FUNCTION get_customer_balance (
        p_customer_id IN customers.customer_id%TYPE
    ) RETURN NUMBER
    IS
        v_balance NUMBER;
    BEGIN
        SELECT NVL(SUM(total_amount), 0)
        INTO   v_balance
        FROM   orders
        WHERE  customer_id = p_customer_id
          AND  status NOT IN ('CANCELLED', 'ARCHIVED');

        RETURN v_balance;
    END get_customer_balance;

    -- -----------------------------------------------------------------------
    FUNCTION calc_discount (
        p_amount IN NUMBER,
        p_tier   IN customers.tier%TYPE
    ) RETURN NUMBER
    IS
    BEGIN
        RETURN CASE p_tier
            WHEN 'GOLD'   THEN 0.20
            WHEN 'SILVER' THEN 0.10
            WHEN 'BRONZE' THEN 0.05
            ELSE               0.00
        END;
    END calc_discount;

    -- -----------------------------------------------------------------------
    PROCEDURE create_order (
        p_customer_id IN  customers.customer_id%TYPE,
        p_order_id    OUT orders.order_id%TYPE
    )
    IS
        v_credit_limit  customers.credit_limit%TYPE;
        v_tier          customers.tier%TYPE;
        v_balance       NUMBER;
        v_new_id        orders.order_id%TYPE;
    BEGIN
        SELECT credit_limit, tier
        INTO   v_credit_limit, v_tier
        FROM   customers
        WHERE  customer_id = p_customer_id;

        v_balance := get_customer_balance(p_customer_id);    -- intra-package call

        IF v_balance >= v_credit_limit THEN
            RAISE_APPLICATION_ERROR(-20100,
                'Customer ' || p_customer_id || ' has reached credit limit');
        END IF;

        SELECT orders_seq.NEXTVAL INTO v_new_id FROM DUAL;   -- [oracle] sequence NEXTVAL

        INSERT INTO orders (order_id, customer_id, order_date, status, discount_rate)
        VALUES (v_new_id, p_customer_id, SYSDATE, 'OPEN',
                calc_discount(v_balance, v_tier));            -- intra-package call

        p_order_id := v_new_id;
        DBMS_OUTPUT.PUT_LINE('order created: ' || v_new_id); -- [oracle] DBMS_OUTPUT

    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20099,
                'Customer not found: ' || p_customer_id);
    END create_order;

    -- -----------------------------------------------------------------------
    PROCEDURE fulfill_order (
        p_order_id IN orders.order_id%TYPE
    )
    IS
        v_item_cnt  NUMBER;
        v_backlog   NUMBER;

        -- Row generator: last 7 daily buckets (illustrates CONNECT BY usage).
        CURSOR c_week IS
            SELECT TRUNC(SYSDATE) - (LEVEL - 1) AS day
            FROM   DUAL
            CONNECT BY LEVEL <= 7;                            -- [oracle] CONNECT BY

    BEGIN
        SELECT COUNT(*)
        INTO   v_item_cnt
        FROM   order_items
        WHERE  order_id = p_order_id;

        IF v_item_cnt = 0 THEN
            RAISE_APPLICATION_ERROR(-20102,
                'Order ' || p_order_id || ' has no line items');
        END IF;

        UPDATE orders
           SET status       = 'FULFILLED',
               fulfilled_at = SYSDATE
         WHERE order_id     = p_order_id
           AND status       = 'OPEN';

        SELECT COUNT(*)
        INTO   v_backlog
        FROM   orders
        WHERE  status = 'COMPLETED';

        IF v_backlog > 1000 THEN
            archive_old_orders(p_months => 6);                -- cross-object call
        END IF;

        COMMIT;
    EXCEPTION
        WHEN OTHERS THEN
            ROLLBACK;
            RAISE;
    END fulfill_order;

END pkg_order_mgmt;
/
