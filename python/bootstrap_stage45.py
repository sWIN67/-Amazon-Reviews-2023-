"""
Служебный скрипт подготовки этапов 4-5:
 1) создаёт sql/triggers_functions.sql и sql/roles.sql;
 2) исправляет fan-out в витрине sql/queries.sql (долг отдельно от платежей);
 3) удаляет случайную копию python/queries.sql;
 4) синхронизирует identity-последовательности после загрузки с явными id.
Запуск: python python/bootstrap_stage45.py
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "sql"

TRIGGERS = """-- ============================================================================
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
"""

ROLES = """-- ============================================================================
-- roles.sql — Этап 5. DCL: роли и привилегии по матрице доступа.
-- ============================================================================
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'credit_analyst') THEN
        CREATE ROLE credit_analyst LOGIN PASSWORD 'analyst_demo';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'credit_operator') THEN
        CREATE ROLE credit_operator LOGIN PASSWORD 'operator_demo';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'loan_committee') THEN
        CREATE ROLE loan_committee LOGIN PASSWORD 'committee_demo';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'db_admin') THEN
        CREATE ROLE db_admin LOGIN PASSWORD 'admin_demo';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'auditor') THEN
        CREATE ROLE auditor LOGIN PASSWORD 'auditor_demo';
    END IF;
END $$;

GRANT USAGE ON SCHEMA credit TO credit_analyst, credit_operator, loan_committee, db_admin, auditor;
REVOKE ALL ON ALL TABLES IN SCHEMA credit FROM PUBLIC;

-- Аналитик: обезличенные витрины + открытые данные
GRANT SELECT ON credit.mv_seller_risk, credit.v_guarantor_anon,
                credit.product, credit.category, credit.product_category,
                credit.review, credit.customer, credit.sales_estimate
    TO credit_analyst;

-- Оператор: ввод договоров/залогов/платежей, ПДн только на вставку
GRANT SELECT, INSERT, UPDATE ON credit.loan_contract, credit.collateral,
                                credit.stock_batch, credit.warehouse, credit.payment
    TO credit_operator;
GRANT INSERT ON credit.guarantor TO credit_operator;
GRANT SELECT ON credit.seller, credit.product, credit.financials TO credit_operator;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA credit TO credit_operator;

-- Комитет: читает всё, меняет только статус (колоночная привилегия)
GRANT SELECT ON ALL TABLES IN SCHEMA credit TO loan_committee;
GRANT UPDATE (status) ON credit.loan_contract TO loan_committee;
GRANT INSERT ON credit.risk_assessment TO loan_committee;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA credit TO loan_committee;

-- Админ и аудитор
GRANT ALL ON ALL TABLES IN SCHEMA credit TO db_admin;
GRANT ALL ON ALL SEQUENCES IN SCHEMA credit TO db_admin;
GRANT SELECT ON credit.audit_log TO auditor;
"""

NEW_CTE = (
    "debt AS (\n"
    "    SELECT lc.seller_id, sum(lc.amount) AS total_loans\n"
    "    FROM credit.loan_contract lc\n"
    "    WHERE lc.status <> 'CLOSED'\n"
    "    GROUP BY lc.seller_id\n"
    "),\n"
    "outst AS (\n"
    "    SELECT lc.seller_id,\n"
    "           sum(p.amount) FILTER (WHERE p.paid_date IS NULL) AS outstanding\n"
    "    FROM credit.loan_contract lc\n"
    "    JOIN credit.payment p ON p.contract_id = lc.contract_id\n"
    "    GROUP BY lc.seller_id\n"
    "),\n"
    "coll AS ("
)


def patch_queries() -> None:
    p = SQL / "queries.sql"
    q = p.read_text(encoding="utf-8")
    if "outst AS" in q:
        print("queries.sql уже исправлен")
        return
    marker = "CREATE MATERIALIZED VIEW credit.mv_seller_risk AS"
    i = q.index(marker)
    head, tail = q[:i], q[i:]
    tail, n = re.subn(r"debt AS \(.*?\),\s*coll AS \(", NEW_CTE, tail, flags=re.S)
    if n != 1:
        raise SystemExit("Не нашёл CTE debt в витрине — пришли sql/queries.sql")
    tail = re.sub(r"coalesce\(d\.outstanding,\s*0\)", "coalesce(o.outstanding, 0)", tail)
    tail = re.sub(r"LEFT JOIN debt d\s+ON d\.seller_id = s\.seller_id",
                  "LEFT JOIN debt d ON d.seller_id = s.seller_id\n"
                  "LEFT JOIN outst o ON o.seller_id = s.seller_id", tail)
    p.write_text(head + tail, encoding="utf-8")
    print("queries.sql: fan-out исправлен (долг отдельно от платежей)")


def sync_sequences() -> None:
    load_dotenv(ROOT / ".env")
    conn = psycopg.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", 5433)),
        dbname=os.getenv("PGDATABASE", "marketplace_credit"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD", "postgres"),
    )
    pairs = [("seller", "seller_id"), ("category", "category_id"),
             ("warehouse", "warehouse_id"), ("stock_batch", "batch_id"),
             ("loan_contract", "contract_id")]
    with conn, conn.cursor() as cur:
        for t, c in pairs:
            cur.execute(
                f"SELECT setval(pg_get_serial_sequence('credit.{t}','{c}'),"
                f" (SELECT coalesce(max({c}), 1) FROM credit.{t}))")
            print("  sequence синхронизирована:", t)
    conn.close()


def main() -> None:
    (SQL / "triggers_functions.sql").write_text(TRIGGERS, encoding="utf-8")
    print("создан sql/triggers_functions.sql")
    (SQL / "roles.sql").write_text(ROLES, encoding="utf-8")
    print("создан sql/roles.sql")
    patch_queries()
    stray = ROOT / "python" / "queries.sql"
    if stray.exists():
        stray.unlink()
        print("удалена лишняя копия python/queries.sql")
    print("Синхронизация identity-последовательностей ...")
    sync_sequences()
    print("Готово.")


if __name__ == "__main__":
    main()