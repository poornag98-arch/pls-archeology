-- archive_old_orders.sql
-- Standalone procedure.
-- Moves completed orders older than p_months into orders_archive, batch-bounded.
--
-- Tables read  : orders, order_items
-- Tables written: orders_archive, order_items  (delete), orders (delete)
-- Oracle-only  : ROWNUM (line 17), DBMS_OUTPUT (lines 22, 37), DBMS_UTILITY (line 42)

CREATE OR REPLACE PROCEDURE archive_old_orders (
    p_months     IN NUMBER DEFAULT 12,
    p_batch_size IN NUMBER DEFAULT 500
)
AS
    v_cutoff  DATE   := ADD_MONTHS(SYSDATE, -p_months);
    v_count   NUMBER := 0;

    CURSOR c_stale IS
        SELECT order_id, customer_id, order_date, total_amount
        FROM   orders
        WHERE  status     = 'COMPLETED'
          AND  order_date < v_cutoff
          AND  ROWNUM    <= p_batch_size;          -- [oracle] ROWNUM for batch cap

BEGIN
    DBMS_OUTPUT.PUT_LINE(                          -- [oracle] DBMS_OUTPUT
        'Archiving orders older than ' || TO_CHAR(v_cutoff, 'YYYY-MM-DD')
    );

    FOR r IN c_stale LOOP
        INSERT INTO orders_archive
            (order_id, customer_id, order_date, total_amount, archived_at)
        VALUES
            (r.order_id, r.customer_id, r.order_date, r.total_amount, SYSDATE);

        DELETE FROM order_items WHERE order_id = r.order_id;
        DELETE FROM orders       WHERE order_id = r.order_id;

        v_count := v_count + 1;
    END LOOP;

    COMMIT;
    DBMS_OUTPUT.PUT_LINE('Archived ' || v_count || ' order(s).');  -- [oracle] DBMS_OUTPUT

EXCEPTION
    WHEN OTHERS THEN
        ROLLBACK;
        DBMS_OUTPUT.PUT_LINE(DBMS_UTILITY.FORMAT_ERROR_STACK);     -- [oracle] DBMS_UTILITY
        RAISE;
END archive_old_orders;
/
