# База данных кредитования продавцов маркетплейса (Amazon Reviews 2023)


Автор: Трусов Фёдор.

## Легенда
Банк кредитует продавцов маркетплейса под залог товарных остатков на складе.
Система оценивает выручку продавца по динамике продаж (реальные отзывы Amazon),
считает залоговую стоимость партий товара и присваивает уровень кредитного риска
(HIGH / MEDIUM / LOW). Кредитный комитет утверждает договоры; триггер запрещает
выдачу кредита свыше 50% выручки за прошлый год.

## Данные
- Источник: Amazon Reviews 2023 (McAuley Lab, UCSD),
  https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023
- Категория Toys_and_Games: 4 752 760 строк (890 874 товара, 3 861 886 отзывов,
  105 232 продавца, 924 категории).
- Реальные данные: товары, продавцы, цены, категории, рейтинги, даты отзывов.
- Синтетика (генератор, random_state=42): договоры, залоги, поручители,
  финпоказатели, платежи; sales_estimate посчитана из реальных отзывов.
- Скачивание и профилирование воспроизводимы: python/download_data.py,
  python/profile_data.py → docs/analysis/profiling.md.

## Структура репозитория
docs/analysis (data_map, access_matrix, profiling, data_flow, explain_results),
docs/diagrams (er_diagram), sql/ (schema, queries, triggers_functions, roles),
python/ (download_data, profile_data, etl_load, db_access, explain_bench),
README.md, report.pdf.

## Воспроизведение
1. pip install -r requirements.txt
2. docker compose up -d   # PostgreSQL 16; хостовый порт 5433 -> контейнерный 5432
3. python python/download_data.py --category Toys_and_Games
4. python python/profile_data.py
5. docker exec -i marketplace_credit_db psql -U postgres -d marketplace_credit -v ON_ERROR_STOP=1 < sql/schema.sql
6. python python/etl_load.py
7. docker exec -i marketplace_credit_db psql -U postgres -d marketplace_credit < sql/queries.sql
8. docker exec -i marketplace_credit_db psql -U postgres -d marketplace_credit < sql/triggers_functions.sql
9. docker exec -i marketplace_credit_db psql -U postgres -d marketplace_credit < sql/roles.sql   # строго последним: DROP/CREATE представлений сбрасывает GRANT
10. python python/db_access.py
11. docker restart + python python/explain_bench.py --phase before / --phase after

## Схема: 16 таблиц, 285 месячных партиций review
seller (заёмщик), product, category, product_category, customer, review
(партицирована по месяцам), sales_estimate, financials, warehouse, stock_batch,
loan_contract, collateral, guarantor, payment, risk_assessment, audit_log.
Ограничения: PK, FK, NOT NULL, UNIQUE, CHECK на всех таблицах
(примеры: CHECK rating BETWEEN 1.0 AND 5.0; CHECK inn ~ '^\d{10}$|^\d{12}$';
CHECK discount_pct BETWEEN 0 AND 90; UNIQUE (contract_id, batch_id)).

### Индексы и обоснование
| Индекс | Тип | Обоснование |
| --- | --- | --- |
| idx_review_parent_asin | B-tree | join отзывов с товарами, агрегаты по товару |
| idx_review_ts_brin | BRIN | строки физически упорядочены по времени; узкие диапазоны дат |
| idx_product_seller | B-tree | товары продавца (витрина, Q6) |
| idx_product_title_gin | GIN | полнотекстовый поиск названия (Q7) |
| idx_payment_contract | B-tree | платежи по договору (Q1) |
| idx_collateral_contract | B-tree | залоги по договору (Q2) |
| idx_loan_seller, idx_stock_product | B-tree | поддержки FK-join |
| idx_mv_seller_risk_id | unique B-tree | REFRESH MATERIALIZED VIEW CONCURRENTLY |

## Роли и доступ (Этап 5)
credit_analyst (только mv_seller_risk, v_guarantor_anon и открытые таблицы),
credit_operator (ввод договоров/залогов/платежей, ПДн только INSERT),
loan_committee (SELECT всё + колоночный GRANT UPDATE (status) ON loan_contract),
db_admin (ALL), auditor (SELECT audit_log). REVOKE ALL FROM PUBLIC.
Запреты продемонстрированы скриншотами (permission denied).

## Аналитика (Этап 3)
8 запросов: ТОП-5 заёмщиков по прибыли с непогашенными кредитами (CTE+JOIN);
договоры с обеспечением < 80% (оконные SUM/ROW_NUMBER); категории с негативом
(JOIN+GROUP BY+FILTER); витрина mv_seller_risk (MATERIALIZED VIEW + REFRESH);
v_guarantor_anon (VIEW, обезличивание); динамика отзывов продавца;
полнотекстовый поиск (GIN); платёжная дисциплина.

## EXPLAIN ANALYZE (Этап 7)
Методика: перед каждой фазой контейнер перезапускался (чистый shared_buffers),
в начале фазы — pg_stat_statements_reset(); полные планы — в
docs/analysis/explain_results.md.

| Запрос | Индекс | Время до (ms) | Время после (ms) | Тип сканирования до/после |
| --- | --- | --- | --- | --- |
| Q3 категории с негативом | BRIN review_ts | 1516.2 | 1754.7 | Seq Scan → Index Scan / Index Only Scan |
| Q6 динамика продавца | B-tree product(seller_id) | 874.2 | 697.5 | Seq Scan → Bitmap Index/Heap Scan |
| Q7 поиск названия | GIN tsvector | 147.3 | 1.4 | Seq Scan → Bitmap Index Scan (GIN) |
| Q1 ТОП-