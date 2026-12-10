-- ============================================================================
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
