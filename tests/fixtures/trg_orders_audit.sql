-- trg_orders_audit.sql
-- Row-level AFTER trigger on orders.
-- Appends one audit row per DML operation; swallows its own errors so it never
-- rolls back the calling transaction.
--
-- Tables read  : (none — uses :NEW / :OLD pseudo-records)
-- Tables written: audit_log
-- Sequences used: audit_log_seq.NEXTVAL (line 27)
-- Oracle-only  : audit_log_seq.NEXTVAL (line 27), SYS_CONTEXT (line 34),
--                INSERTING/UPDATING/DELETING predicates (lines 19-23)

CREATE OR REPLACE TRIGGER trg_orders_audit
    AFTER INSERT OR UPDATE OR DELETE ON orders
    FOR EACH ROW
DECLARE
    v_op     audit_log.operation%TYPE;
    v_log_id audit_log.log_id%TYPE;
BEGIN
    v_op := CASE
        WHEN INSERTING THEN 'INSERT'                          -- [oracle] DML predicate
        WHEN UPDATING  THEN 'UPDATE'                          -- [oracle] DML predicate
        WHEN DELETING  THEN 'DELETE'                          -- [oracle] DML predicate
    END;

    SELECT audit_log_seq.NEXTVAL                             -- [oracle] sequence NEXTVAL
    INTO   v_log_id
    FROM   DUAL;

    INSERT INTO audit_log (
        log_id,
        table_name,
        operation,
        record_id,
        old_status,
        new_status,
        changed_by,
        changed_at
    ) VALUES (
        v_log_id,
        'ORDERS',
        v_op,
        COALESCE(:NEW.order_id, :OLD.order_id),
        :OLD.status,
        :NEW.status,
        SYS_CONTEXT('USERENV', 'SESSION_USER'),              -- [oracle] SYS_CONTEXT
        SYSDATE
    );

EXCEPTION
    WHEN OTHERS THEN
        NULL;  -- audit must not abort the business transaction
END trg_orders_audit;
/
