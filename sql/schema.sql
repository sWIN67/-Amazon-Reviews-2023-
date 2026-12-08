-- ============================================================================
-- schema.sql — БД «Кредитование продавцов маркетплейса» (Amazon Reviews 2023)
-- PostgreSQL 16. Схема: credit. Объём источника: 4 752 760 строк (profiling.md)
-- Запуск:
--   docker exec -i marketplace_credit_db psql -U postgres -d marketplace_credit ^
--          -v ON_ERROR_STOP=1 < sql\schema.sql
-- ============================================================================
BEGIN;

CREATE SCHEMA IF NOT EXISTS credit;
SET search_path TO credit;

-- Расширения для этапов 4 и 7 (статистика запросов и использование диска)
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
CREATE EXTENSION IF NOT EXISTS pgstattuple;

-- ----------------------------------------------------------------------------
-- 1. seller — заёмщик (продавец маркетплейса). Источник: meta.store (105 232)
-- ----------------------------------------------------------------------------
CREATE TABLE seller (
    seller_id     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seller_name   VARCHAR(200) NOT NULL UNIQUE,          -- естественный ключ из meta.store
    legal_form    VARCHAR(10)  NOT NULL DEFAULT 'ООО'
                  CHECK (legal_form IN ('ИП', 'ООО', 'АО')),
    inn           VARCHAR(12)  NOT NULL UNIQUE           -- коммерческая тайна
                  CHECK (inn ~ '^\d{10}$|^\d{12}$'),
    contact_email VARCHAR(100),                          -- ПДн для ИП-владельцев
    registered_at DATE         NOT NULL DEFAULT CURRENT_DATE,
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE
);

-- ----------------------------------------------------------------------------
-- 2. product — товар (реальные данные Amazon, 890 874 строки, дублей 0)
-- ----------------------------------------------------------------------------
CREATE TABLE product (
    parent_asin    VARCHAR(10)  PRIMARY KEY,             -- естественный ключ B006GBITXC
    seller_id      BIGINT       REFERENCES seller (seller_id),  -- NULL: 0.6% товаров без store
    title          TEXT         NOT NULL,
    price          NUMERIC(12,2) CHECK (price >= 0),     -- NULL: 51.88% строк источника без цены
    average_rating NUMERIC(3,2) NOT NULL CHECK (average_rating BETWEEN 0 AND 5),
    rating_number  INTEGER      NOT NULL CHECK (rating_number >= 0),
    main_category  VARCHAR(150) NOT NULL DEFAULT 'Toys_and_Games'
);

-- ----------------------------------------------------------------------------
-- 3–4. category / product_category — нормализация массива meta.categories
-- ----------------------------------------------------------------------------
CREATE TABLE category (
    category_id        INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_name      VARCHAR(150) NOT NULL UNIQUE,
    parent_category_id INTEGER REFERENCES category (category_id)
);

CREATE TABLE product_category (
    product_asin VARCHAR(10) NOT NULL REFERENCES product (parent_asin) ON DELETE CASCADE,
    category_id  INTEGER     NOT NULL REFERENCES category (category_id) ON DELETE CASCADE,
    PRIMARY KEY (product_asin, category_id)
);

-- ----------------------------------------------------------------------------
-- 5. customer — покупатель; user_id уже псевдонимизирован источником
-- ----------------------------------------------------------------------------
CREATE TABLE customer (
    user_id         VARCHAR(32) PRIMARY KEY,
    first_review_at TIMESTAMPTZ,
    last_review_at  TIMESTAMPTZ,
    review_count    INTEGER NOT NULL DEFAULT 0 CHECK (review_count >= 0)
);

-- ----------------------------------------------------------------------------
-- 6. review — факт-таблица (3 861 886 строк), партицирование по месяцам
-- ----------------------------------------------------------------------------
CREATE TABLE review (
    review_id   BIGINT GENERATED ALWAYS AS IDENTITY,
    user_id     VARCHAR(32)  NOT NULL REFERENCES customer (user_id),
    parent_asin VARCHAR(10)  NOT NULL REFERENCES product (parent_asin),
    rating      NUMERIC(2,1) NOT NULL CHECK (rating BETWEEN 1.0 AND 5.0),
    review_ts   TIMESTAMPTZ  NOT NULL,                   -- из epoch ms источника
    PRIMARY KEY (review_id, review_ts)                  -- PK обязан включать ключ партицирования
) PARTITION BY RANGE (review_ts);

-- Партиции 2000-01 … 2023-09 (диапазон источника: 2000-03-09 … 2023-09-11)
DO $$
DECLARE d DATE := DATE '2000-01-01';
BEGIN
    WHILE d < DATE '2023-10-01' LOOP
        EXECUTE format(
            'CREATE TABLE IF NOT EXISTS review_%s PARTITION OF review
             FOR VALUES FROM (%L) TO (%L)',
            to_char(d, 'YYYY_MM'), d, d + INTERVAL '1 month');
        d := d + INTERVAL '1 month';
    END LOOP;
END $$;

-- ----------------------------------------------------------------------------
-- 7–8. Выручка: месячная оценка и годовые финпоказатели (коммерческая тайна)
-- ----------------------------------------------------------------------------
CREATE TABLE sales_estimate (
    seller_id         BIGINT       NOT NULL REFERENCES seller (seller_id) ON DELETE CASCADE,
    month             DATE         NOT NULL CHECK (month = date_trunc('month', month)),
    units_estimated   INTEGER      NOT NULL CHECK (units_estimated >= 0),
    revenue_estimated NUMERIC(14,2) NOT NULL CHECK (revenue_estimated >= 0),
    PRIMARY KEY (seller_id, month)
);

CREATE TABLE financials (
    seller_id  BIGINT       NOT NULL REFERENCES seller (seller_id) ON DELETE CASCADE,
    year       INTEGER      NOT NULL CHECK (year BETWEEN 1995 AND 2030),
    revenue    NUMERIC(14,2) NOT NULL CHECK (revenue >= 0),
    net_profit NUMERIC(14,2) NOT NULL,                   -- прибыль может быть отрицательной
    PRIMARY KEY (seller_id, year)
);

-- ----------------------------------------------------------------------------
-- 9–10. Склады и партии товара (основа залоговой оценки)
-- ----------------------------------------------------------------------------
CREATE TABLE warehouse (
    warehouse_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seller_id    BIGINT       NOT NULL REFERENCES seller (seller_id) ON DELETE CASCADE,
    city         VARCHAR(100) NOT NULL,
    address      VARCHAR(250) NOT NULL,                  -- коммерческая тайна
    capacity_units INTEGER    NOT NULL CHECK (capacity_units > 0)
);

CREATE TABLE stock_batch (
    batch_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    warehouse_id    BIGINT       NOT NULL REFERENCES warehouse (warehouse_id),
    product_asin    VARCHAR(10)  NOT NULL REFERENCES product (parent_asin),
    qty             INTEGER      NOT NULL CHECK (qty > 0),
    unit_cost       NUMERIC(12,2) NOT NULL CHECK (unit_cost >= 0),
    received_at     DATE         NOT NULL,
    expires_at      DATE         CHECK (expires_at IS NULL OR expires_at > received_at),
    appraisal_value NUMERIC(14,2) NOT NULL CHECK (appraisal_value >= 0)  -- залоговая оценка партии
);

-- ----------------------------------------------------------------------------
-- 11–12. Кредитный договор и залог по нему
-- ----------------------------------------------------------------------------
CREATE TABLE loan_contract (
    contract_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seller_id   BIGINT        NOT NULL REFERENCES seller (seller_id),
    amount      NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    rate_pct    NUMERIC(5,2)  NOT NULL CHECK (rate_pct BETWEEN 0.01 AND 99.99),
    issued_at   DATE          NOT NULL,
    term_months INTEGER       NOT NULL CHECK (term_months BETWEEN 1 AND 120),
    status      VARCHAR(20)   NOT NULL DEFAULT 'ACTIVE'
                CHECK (status IN ('ACTIVE', 'CLOSED', 'OVERDUE', 'DEFAULT'))
);

CREATE TABLE collateral (
    collateral_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contract_id   BIGINT        NOT NULL REFERENCES loan_contract (contract_id) ON DELETE CASCADE,
    batch_id      BIGINT        NOT NULL REFERENCES stock_batch (batch_id),
    pledged_value NUMERIC(14,2) NOT NULL CHECK (pledged_value > 0),
    discount_pct  INTEGER       NOT NULL DEFAULT 30 CHECK (discount_pct BETWEEN 0 AND 90),
    UNIQUE (contract_id, batch_id)
);

-- ----------------------------------------------------------------------------
-- 13. guarantor — поручитель (ПДн: 152-ФЗ; паспорт хранится только как хеш)
-- ----------------------------------------------------------------------------
CREATE TABLE guarantor (
    guarantor_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contract_id   BIGINT       NOT NULL REFERENCES loan_contract (contract_id) ON DELETE CASCADE,
    full_name     VARCHAR(150) NOT NULL,                 -- ПДн
    passport_hash CHAR(64)     NOT NULL UNIQUE,          -- ПДн, только SHA-256
    phone_masked  VARCHAR(20)  NOT NULL,                 -- ПДн, маска +7 *** ***-**-42
    relationship  VARCHAR(50)
);

-- ----------------------------------------------------------------------------
-- 14. payment — график и факт платежей
-- ----------------------------------------------------------------------------
CREATE TABLE payment (
    payment_id  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contract_id BIGINT        NOT NULL REFERENCES loan_contract (contract_id) ON DELETE CASCADE,
    due_date    DATE          NOT NULL,
    paid_date   DATE,
    amount      NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    status      VARCHAR(12)   NOT NULL DEFAULT 'SCHEDULED'
                CHECK (status IN ('SCHEDULED', 'PAID', 'OVERDUE')),
    UNIQUE (contract_id, due_date)
);

-- ----------------------------------------------------------------------------
-- 15. risk_assessment — результат функции fn_risk_level (этап 4)
-- ----------------------------------------------------------------------------
CREATE TABLE risk_assessment (
    assessment_id    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    contract_id      BIGINT        NOT NULL REFERENCES loan_contract (contract_id) ON DELETE CASCADE,
    assessed_at      TIMESTAMPTZ   NOT NULL DEFAULT now(),
    risk_level       VARCHAR(6)    NOT NULL CHECK (risk_level IN ('HIGH', 'MEDIUM', 'LOW')),
    debt_to_revenue  NUMERIC(6,3)  NOT NULL CHECK (debt_to_revenue >= 0)
);

-- ----------------------------------------------------------------------------
-- 16. audit_log — журнал изменений ПДн и коммерческой тайны (триггер этапа 4)
-- ----------------------------------------------------------------------------
CREATE TABLE audit_log (
    audit_id   BIGSERIAL     PRIMARY KEY,
    table_name TEXT          NOT NULL,
    operation  TEXT          NOT NULL CHECK (operation IN ('INSERT', 'UPDATE', 'DELETE')),
    changed_at TIMESTAMPTZ   NOT NULL DEFAULT now(),
    changed_by TEXT          NOT NULL DEFAULT current_user,
    old_data   JSONB,
    new_data   JSONB
);

-- ============================================================================
-- ИНДЕКСЫ (минимум 3, все участвуют в запросах queries.sql)
-- ============================================================================
-- B-tree: соединение отзывов с товарами и агрегаты по товару (запросы 3, 6)
CREATE INDEX idx_review_parent_asin ON review (parent_asin);
-- BRIN: отзывы физически упорядочены по времени — дешёвые диапазонные сканы по датам
CREATE INDEX idx_review_ts_brin ON review USING BRIN (review_ts);
-- B-tree: товары конкретного продавца (витрина и запрос ТОП-5)
CREATE INDEX idx_product_seller ON product (seller_id);
-- GIN: полнотекстовый поиск по названию товара (запрос 7)
CREATE INDEX idx_product_title_gin ON product USING GIN (to_tsvector('simple', title));
-- B-tree: обязательные запросы 1–2 (залог и платежи по договору)
CREATE INDEX idx_collateral_contract ON collateral (contract_id);
CREATE INDEX idx_payment_contract    ON payment (contract_id);
CREATE INDEX idx_loan_seller         ON loan_contract (seller_id);
CREATE INDEX idx_stock_product       ON stock_batch (product_asin);

COMMIT;