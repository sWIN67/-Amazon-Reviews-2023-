-- ============================================================================
-- queries.sql — Этап 3. Аналитические запросы и витрина данных
-- Запуск: docker exec -i marketplace_credit_db psql -U postgres
--         -d marketplace_credit < sql\queries.sql
-- ============================================================================
SET search_path TO credit;

-- ----------------------------------------------------------------------------
-- Запрос 1 (ОБЯЗАТЕЛЬНЫЙ: CTE + JOIN).
-- Цель: ТОП-5 заёмщиков по чистой прибыли за последний отчётный год
--       с общей суммой непогашенных кредитов (неоплаченные платежи).
-- Приёмы: CTE (last_year, profit, debt), JOIN, FILTER, LEFT JOIN.
-- ----------------------------------------------------------------------------
WITH last_year AS (
    SELECT max(year) AS y FROM credit.financials
),
profit AS (
    SELECT f.seller_id, f.revenue, f.net_profit
    FROM credit.financials f
    JOIN last_year ly ON f.year = ly.y
),
debt AS (
    SELECT lc.seller_id,
           sum(p.amount) FILTER (WHERE p.paid_date IS NULL) AS outstanding_debt,
           count(DISTINCT lc.contract_id) AS contracts_cnt
    FROM credit.loan_contract lc
    JOIN credit.payment p ON p.contract_id = lc.contract_id
    GROUP BY lc.seller_id
)
SELECT s.seller_id,
       s.seller_name,
       pr.net_profit,
       pr.revenue,
       coalesce(d.outstanding_debt, 0) AS outstanding_debt,
       coalesce(d.contracts_cnt, 0)    AS contracts_cnt
FROM profit pr
JOIN credit.seller s  ON s.seller_id = pr.seller_id
LEFT JOIN debt d      ON d.seller_id = pr.seller_id
ORDER BY pr.net_profit DESC
LIMIT 5;

-- ----------------------------------------------------------------------------
-- Запрос 2 (ОБЯЗАТЕЛЬНЫЙ: оконные функции).
-- Цель: договоры, где суммарное обеспечение < 80% суммы кредита.
-- Приёмы: SUM() OVER (PARTITION BY ...) — сумма залога по договору без GROUP BY,
--         ROW_NUMBER() OVER (...) — схлопывание строк залога до одной на договор.
-- ----------------------------------------------------------------------------
SELECT contract_id, seller_id, amount, pledged_total, coverage_pct
FROM (
    SELECT lc.contract_id,
           lc.seller_id,
           lc.amount,
           sum(c.pledged_value) OVER w                        AS pledged_total,
           round(100.0 * sum(c.pledged_value) OVER w / lc.amount, 1) AS coverage_pct,
           row_number() OVER (PARTITION BY lc.contract_id
                              ORDER BY c.collateral_id)       AS rn
    FROM credit.loan_contract lc
    JOIN credit.collateral c ON c.contract_id = lc.contract_id
    WINDOW w AS (PARTITION BY lc.contract_id)
) t
WHERE rn = 1
  AND pledged_total < 0.8 * amount
ORDER BY coverage_pct ASC
LIMIT 50;

-- ----------------------------------------------------------------------------
-- Запрос 3 (ОБЯЗАТЕЛЬНЫЙ: JOIN + GROUP BY, задача на выбор).
-- Цель: категории товаров с высокой долей негативных отзывов (rating <= 2) —
--       сигнал неликвидности залогового товара для кредитного комитета.
-- Приёмы: 4 таблицы JOIN, GROUP BY, HAVING, FILTER. Тяжёлый: сканирует review.
-- ----------------------------------------------------------------------------
SELECT cat.category_name,
       count(*)                                            AS reviews_cnt,
       round(avg(r.rating), 2)                             AS avg_rating,
       count(*) FILTER (WHERE r.rating <= 2)               AS negative_cnt,
       round(100.0 * count(*) FILTER (WHERE r.rating <= 2)
             / count(*), 1)                                AS negative_share_pct
FROM credit.review r
JOIN credit.product p          ON p.parent_asin  = r.parent_asin
JOIN credit.product_category pc ON pc.product_asin = p.parent_asin
JOIN credit.category cat       ON cat.category_id = pc.category_id
WHERE r.review_ts >= DATE '2022-01-01'
GROUP BY cat.category_name
HAVING count(*) >= 1000
ORDER BY negative_share_pct DESC
LIMIT 20;

-- ----------------------------------------------------------------------------
-- Запрос 4 (ОБЯЗАТЕЛЬНЫЙ: MATERIALIZED VIEW + REFRESH).
-- Витрина: заёмщик + финпоказатели + кредитная нагрузка + уровень риска.
-- Обезличена: нет ИНН, email, поручителей — пригодно для роли credit_analyst.
-- ----------------------------------------------------------------------------
DROP MATERIALIZED VIEW IF EXISTS credit.mv_seller_risk;
CREATE MATERIALIZED VIEW credit.mv_seller_risk AS
WITH ly AS (SELECT max(year) AS y FROM credit.financials),
fin AS (
    SELECT f.seller_id, f.revenue, f.net_profit
    FROM credit.financials f JOIN ly ON f.year = ly.y
),
debt AS (
    SELECT lc.seller_id, sum(lc.amount) AS total_loans
    FROM credit.loan_contract lc
    WHERE lc.status <> 'CLOSED'
    GROUP BY lc.seller_id
),
outst AS (
    SELECT lc.seller_id,
           sum(p.amount) FILTER (WHERE p.paid_date IS NULL) AS outstanding
    FROM credit.loan_contract lc
    JOIN credit.payment p ON p.contract_id = lc.contract_id
    GROUP BY lc.seller_id
),
coll AS (
    SELECT lc.seller_id, sum(c.pledged_value) AS pledged
    FROM credit.loan_contract lc
    JOIN credit.collateral c ON c.contract_id = lc.contract_id
    GROUP BY lc.seller_id
)
SELECT s.seller_id,
       s.seller_name,
       s.legal_form,
       fin.revenue,
       fin.net_profit,
       coalesce(d.total_loans, 0)  AS total_loans,
       coalesce(o.outstanding, 0)  AS outstanding_debt,
       coalesce(co.pledged, 0)     AS pledged_total,
       round(coalesce(d.total_loans, 0) / nullif(fin.revenue, 0), 3) AS debt_to_revenue,
       CASE
           WHEN coalesce(d.total_loans, 0) / nullif(fin.revenue, 0) > 0.5
                OR coalesce(co.pledged, 0) < 0.8 * coalesce(d.total_loans, 0)
               THEN 'HIGH'
           WHEN coalesce(d.total_loans, 0) / nullif(fin.revenue, 0) > 0.25
               THEN 'MEDIUM'
           ELSE 'LOW'
       END AS risk_level
FROM credit.seller s
JOIN fin  ON fin.seller_id = s.seller_id
LEFT JOIN debt d ON d.seller_id = s.seller_id
LEFT JOIN outst o ON o.seller_id = s.seller_id
LEFT JOIN coll co ON co.seller_id = s.seller_id;

-- Уникальный индекс нужен для REFRESH ... CONCURRENTLY (без блокировки чтения)
CREATE UNIQUE INDEX idx_mv_seller_risk_id ON credit.mv_seller_risk (seller_id);
ANALYZE credit.mv_seller_risk;

-- Команды обновления витрины (обычное и конкурентное):
REFRESH MATERIALIZED VIEW credit.mv_seller_risk;
-- REFRESH MATERIALIZED VIEW CONCURRENTLY credit.mv_seller_risk;

-- ----------------------------------------------------------------------------
-- Запрос 5 (VIEW для разграничения доступа, этап 5).
-- Обезличенное представление поручителей: аналитик видит псевдоним и связь,
-- но не ФИО, не хеш паспорта, не телефон (минимизация ПДн, 152-ФЗ).
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW credit.v_guarantor_anon AS
SELECT g.guarantor_id,
       g.contract_id,
       'Поручитель #' || g.guarantor_id AS display_name,
       g.relationship
FROM credit.guarantor g;

-- ----------------------------------------------------------------------------
-- Запрос 6. Помесячная динамика отзывов и рейтинга продавца.
-- Цель: оценка стабильности выручки заёмщика (основа sales_estimate).
-- Приёмы: JOIN + GROUP BY по date_trunc; работает по партициям review.
-- ----------------------------------------------------------------------------
SELECT date_trunc('month', r.review_ts)::date AS month,
       count(*)                               AS reviews_cnt,
       round(avg(r.rating), 2)                AS avg_rating
FROM credit.review r
JOIN credit.product p ON p.parent_asin = r.parent_asin
WHERE p.seller_id = 1          -- подставь любой seller_id
GROUP BY 1
ORDER BY 1;

-- ----------------------------------------------------------------------------
-- Запрос 7. Полнотекстовый поиск товаров по названию (GIN-индекс).
-- Цель: оператор ищет залоговый товар по описанию.
-- Приёмы: to_tsvector @@ plainto_tsquery — задействует idx_product_title_gin.
-- ----------------------------------------------------------------------------
SELECT parent_asin, title, price
FROM credit.product
WHERE to_tsvector('simple', title) @@ plainto_tsquery('simple', 'plush dinosaur')
LIMIT 20;

-- ----------------------------------------------------------------------------
-- Запрос 8. Платёжная дисциплина: продавцы с просрочками.
-- Цель: ранний сигнал дефолта для комитета.
-- Приёмы: JOIN + GROUP BY + HAVING + FILTER.
-- ----------------------------------------------------------------------------
SELECT s.seller_id,
       s.seller_name,
       count(*)                                        AS payments_total,
       count(*) FILTER (WHERE p.status = 'OVERDUE')    AS overdue_cnt,
       round(100.0 * count(*) FILTER (WHERE p.status = 'OVERDUE')
             / count(*), 1)                            AS overdue_pct,
       sum(p.amount) FILTER (WHERE p.paid_date IS NULL) AS unpaid_amount
FROM credit.payment p
JOIN credit.loan_contract lc ON lc.contract_id = p.contract_id
JOIN credit.seller s         ON s.seller_id  = lc.seller_id
GROUP BY s.seller_id, s.seller_name
HAVING count(*) FILTER (WHERE p.status = 'OVERDUE') > 0
ORDER BY unpaid_amount DESC
LIMIT 10;