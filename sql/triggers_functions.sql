-- ============================================================================
-- triggers_functions.sql — Этап 4. Функция риска, триггер лимита, аудит, статистика.
-- ============================================================================
SET search_path TO credit;

-- 1. Функция: id заёмщика -> строка (seller_id, debt_to_revenue, risk_level).
--    Обоснование: единое бизнес-правило риска на стороне БД для всех клиентов.
CREATE OR REPLACE FUNCTION credit.fn_risk_level(p_seller_id BIGINT)
RETURNS TABLE (seller_id BIGINT, debt_to_revenue NUMERIC, risk_level TEXT)
LANGUAGE plpgsql STABLE AS $$
DECLARE
    v_revenue NUMERIC;
    v_debt    NUMERIC;
    v_ratio   NUMERIC;
BEGIN
    SELECT f.revenue INTO v_revenue
    FROM credit.financials f
    WHERE f.seller_id = p_seller_id
    ORDER BY f.year DESC LIMIT 1;

    IF v_revenue IS NULL OR v_revenue <= 0 THEN
        RETURN QUERY SELECT p_seller_id, NULL::NUMERIC, 'HIGH'::TEXT;
        RETURN;
    END IF;

    SELECT coalesce(sum(lc.amount), 0) INTO v_debt
    FROM credit.loan_contract lc
    WHERE lc.seller_id = p_seller_id AND lc.status <> 'CLOSED';

    v_ratio := round(v_debt / v_revenue, 3);
    RETURN QUERY SELECT p_seller_id, v_ratio,
        CASE WHEN v_ratio > 0.5  THEN 'HIGH'
             WHEN v_ratio > 0.25 THEN 'MEDIUM'
             ELSE 'LOW' END;
END $$;

-- 2. Триггер BEFORE INSERT OR UPDATE: кредит <= 50% выручки за прошлый год.
--    Обоснование: правило комитета enforced в БД, обойти из Python/psql нельзя.
CREATE OR REPLACE FUNCTION credit.fn_loan_limit() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_year    INT;
    v_revenue NUMERIC;
BEGIN
    v_year := EXTRACT(YEAR FROM NEW.issued_at)::INT - 1;
    SELECT revenue INTO v_revenue
    FROM credit.financials
    WHERE seller_id = NEW.seller_id AND year = v_year;

    IF v_revenue IS NULL THEN
        RAISE EXCEPTION 'Заёмщик % не имеет отчётности за % год — выдача кредита запрещена',
            NEW.seller_id, v_year;
    END IF;
    IF NEW.amount > 0.5 * v_revenue THEN
        RAISE EXCEPTION 'Сумма кредита % превышает 50%% выручки за % год (выручка=%) — отказ',
            NEW.amount, v_year, v_revenue;
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_loan_limit ON credit.loan_contract;
CREATE TRIGGER trg_loan_limit
    BEFORE INSERT OR UPDATE ON credit.loan_contract
    FOR EACH ROW EXECUTE FUNCTION credit.fn_loan_limit();

-- 3. Аудит ПДн/КТ: кто, когда, таблица, операция, old/new в JSONB.
CREATE OR REPLACE FUNCTION credit.fn_audit() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO credit.audit_log (table_name, operation, changed_by, old_data, new_data)
    VALUES (TG_TABLE_NAME, TG_OP, current_user,
            CASE WHEN TG_OP IN ('UPDATE','DELETE') THEN to_jsonb(OLD) END,
            CASE WHEN TG_OP IN ('INSERT','UPDATE') THEN to_jsonb(NEW) END);
    RETURN COALESCE(NEW, OLD);
END $$;

DO $$
DECLARE t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['guarantor','seller','financials',
                             'loan_contract','collateral','payment'] LOOP
        EXECUTE format(
            'DROP TRIGGER IF EXISTS trg_audit_%I ON credit.%I; '
            'CREATE TRIGGER trg_audit_%I AFTER INSERT OR UPDATE OR DELETE '
            'ON credit.%I FOR EACH ROW EXECUTE FUNCTION credit.fn_audit()', t, t, t, t);
    END LOOP;
END $$;

-- 4. Статистика использования (расширения pg_stat_statements, pgstattuple).
-- 4a. Самые частые и ресурсоёмкие запросы
SELECT calls,
       round(total_exec_time::NUMERIC, 1) AS total_ms,
       round(mean_exec_time::NUMERIC, 1)  AS mean_ms,
       rows, left(query, 80) AS query
FROM pg_stat_statements ORDER BY total_exec_time DESC LIMIT 10;

-- 4b. Использование индексов
SELECT relname, indexrelname, idx_scan, idx_tup_read, idx_tup_fetch
FROM pg_stat_user_indexes WHERE schemaname = 'credit' ORDER BY idx_scan DESC;

-- 4c. Seq-сканы против index-сканов
SELECT relname, seq_scan, seq_tup_read, idx_scan, n_live_tup
FROM pg_stat_user_tables WHERE schemaname = 'credit' ORDER BY seq_tup_read DESC LIMIT 10;

-- 4d. Использование диска
SELECT relname,
       pg_size_pretty(pg_relation_size(relid))       AS table_only,
       pg_size_pretty(pg_indexes_size(relid))        AS indexes,
       pg_size_pretty(pg_total_relation_size(relid)) AS total
FROM pg_stat_user_tables WHERE schemaname = 'credit'
ORDER BY pg_total_relation_size(relid) DESC LIMIT 10;

-- 4e. Физическая заполненность таблицы
SELECT * FROM pgstattuple('credit.product');
