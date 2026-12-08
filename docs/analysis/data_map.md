# Анализ предметной области и карта данных (Этап 1)

Проект: База данных кредитования продавцов маркетплейса (Amazon Reviews 2023).
Источник: https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023
Категория: Toys_and_Games. Объём подвыборки: 47 552 760 строк (см. profiling.md).

## 1. Описание предметной области

Датасет описывает розничную торговлю на онлайн-маркетплейсе: товары, продавцов,
цены, категории и оценки покупателей за 2016–2023 годы. Автоматизируемый процесс —
кредитование продавцов маркетплейса под залог товарных остатков на складе: банк
оценивает выручку продавца по динамике продаж, считает залоговую стоимость партий
товара и принимает решение о выдаче кредита. Пользователи системы: кредитный
оператор (вводит договоры и залоги), кредитный аналитик (готовит оценку риска по
обезличенным данным), кредитный комитет (утверждает договоры и видит финансовую
тайну), администратор БД (роли, бэкапы, аудит). Решения на основе данных: выдача или
отказ в кредите, уровень риска HIGH/MEDIUM/LOW, пересмотр залога при обесценении
партии, отказ в выдаче, если сумма кредита превышает 50% выручки за прошлый год.
Реальные данные датасета — товары, продавцы, цены, категории, оценки и даты;
кредитные сущности (договоры, залоги, поручители, финпоказатели, платежи)
смоделированы генератором с фиксированным random_state=42 для воспроизводимости.

## 2. Сущности, назначение и первичные ключи

| # | Сущность | Назначение | Первичный ключ |
|---|---|---|---|
| 1 | seller | Заёмщик: продавец маркетплейса (ИП/ООО) | seller_id |
| 2 | product | Товар продавца (реальные данные Amazon) | parent_asin |
| 3 | category | Справочник категорий товаров | category_id |
| 4 | product_category | Связь многие-ко-многим товар↔категория | (product_asin, category_id) |
| 5 | customer | Покупатель (псевдонимизированный user_id) | user_id |
| 6 | review | Факт-таблица: оценка товара покупателем; партицируется по месяцам | review_id |
| 7 | sales_estimate | Оценка выручки продавца по месяцам (reviews × price) | (seller_id, month) |
| 8 | financials | Годовые финпоказатели заёмщика: выручка, чистая прибыль | (seller_id, year) |
| 9 | warehouse | Склад продавца, где лежит залоговый товар | warehouse_id |
| 10 | stock_batch | Партия товара на складе: количество, себестоимость, залоговая оценка | batch_id |
| 11 | loan_contract | Кредитный договор: сумма, ставка, срок, статус | contract_id |
| 12 | collateral | Залог по договору: ссылка на партию и залоговая стоимость | collateral_id |
| 13 | guarantor | Поручитель по договору (физлицо, ПДн) | guarantor_id |
| 14 | payment | График и факт платежей по договору | payment_id |
| 15 | risk_assessment | Результат расчёта уровня риска функцией fn_risk_level | assessment_id |
| 16 | audit_log | Журнал изменений ПДн и коммерческой тайны (триггер аудита) | audit_id |

Мощности связей: seller 1—N product; product 1—N review; customer 1—N review;
product N—M category (через product_category); seller 1—N financials (по годам);
seller 1—N warehouse; warehouse 1—N stock_batch; seller 1—N loan_contract;
loan_contract 1—N collateral; collateral N—1 stock_batch; loan_contract 1—N guarantor;
loan_contract 1—N payment; loan_contract 1—N risk_assessment.

## 3. Карта данных

| Источник данных | Сущность | Атрибут | Тип данных | Пример значения | Обязательность | Уникальность | Примечание |
|---|---|---|---|---|---|---|---|
| Amazon meta | product | parent_asin | VARCHAR(10) | B006GBITXC | Да | Да | открытые |
| Amazon meta | product | title | TEXT | Plush Yodelling Pickle | Да | Нет | открытые |
| Amazon meta | product | price | NUMERIC(12,2) | 19.99 | Нет | Нет | открытые |
| Amazon meta | product | average_rating | NUMERIC(3,2) | 4.31 | Нет | Нет | открытые |
| Amazon meta | product | rating_number | INTEGER | 1284 | Нет | Нет | открытые |
| Amazon meta | seller | store (seller_name) | VARCHAR(200) | Pickle Toys LLC | Нет | Нет | открытые |
| Синтетика | seller | inn | CHAR(12) | 771234567890 | Да | Да | коммерческая тайна |
| Синтетика | seller | legal_form | VARCHAR(10) | ИП | Да | Нет | открытые |
| Синтетика | seller | contact_email | VARCHAR(100) | owner@pickle.ru | Нет | Нет | ПДн (ИП) |
| Amazon rating_only | customer | user_id | VARCHAR(32) | AGKASBHYZPGTEPO6LWZPVJWB2BVA | Да | Да | обезличенный идентификатор |
| Amazon rating_only | review | rating | NUMERIC(2,1) | 3.0 | Да | Нет | открытые |
| Amazon rating_only | review | review_ts | TIMESTAMPTZ | 2016-01-13 01:09:42+00 | Да | Нет | открытые |
| Amazon meta | category | category_name | VARCHAR(150) | Toys & Games | Да | Да | открытые |
| Производная | sales_estimate | revenue_estimated | NUMERIC(14,2) | 184500.00 | Да | Нет | коммерческая тайна |
| Синтетика | financials | revenue | NUMERIC(14,2) | 2140000.00 | Да | Нет | коммерческая тайна |
| Синтетика | financials | net_profit | NUMERIC(14,2) | 318000.00 | Да | Нет | коммерческая тайна |
| Синтетика | warehouse | address | VARCHAR(250) | Newark, 15 Commerce Rd | Да | Нет | коммерческая тайна |
| Синтетика | stock_batch | qty | INTEGER | 1200 | Да | Нет | коммерческая тайна |
| Синтетика | stock_batch | appraisal_value | NUMERIC(14,2) | 96000.00 | Да | Нет | коммерческая тайна |
| Синтетика | stock_batch | expires_at | DATE | 2027-05-01 | Нет | Нет | открытые |
| Синтетика | loan_contract | amount | NUMERIC(14,2) | 750000.00 | Да | Нет | коммерческая тайна |
| Синтетика | loan_contract | rate_pct | NUMERIC(5,2) | 14.50 | Да | Нет | коммерческая тайна |
| Синтетика | loan_contract | issued_at | DATE | 2025-03-14 | Да | Нет | коммерческая тайна |
| Синтетика | loan_contract | status | VARCHAR(20) | ACTIVE | Да | Нет | открытые |
| Синтетика | collateral | pledged_value | NUMERIC(14,2) | 540000.00 | Да | Нет | коммерческая тайна |
| Синтетика | guarantor | full_name | VARCHAR(150) | Иванов И. И. | Да | Нет | ПДн (152-ФЗ) |
| Синтетика | guarantor | passport_hash | CHAR(64) | sha256-хеш | Да | Да | ПДн, хранится только хеш |
| Синтетика | guarantor | phone_masked | VARCHAR(20) | +7 *** ***-**-42 | Да | Нет | ПДн, маскируется |
| Синтетика | payment | due_date | DATE | 2025-04-14 | Да | Нет | коммерческая тайна |
| Синтетика | payment | paid_date | DATE | 2025-04-10 | Нет | Нет | коммерческая тайна |
| Функция | risk_assessment | risk_level | VARCHAR(6) | MEDIUM | Да | Нет | коммерческая тайна |
| Функция | risk_assessment | debt_to_revenue | NUMERIC(6,3) | 0.351 | Да | Нет | коммерческая тайна |
| Триггер | audit_log | old_data / new_data | JSONB | {"amount": 750000} | Нет | Нет | журнал, содержит ПДн/КТ |

## 4. Классификация данных

- **Персональные данные (152-ФЗ):** full_name, passport_hash, phone_masked,
  contact_email поручителей и владельцев-ИП. Минимизация: паспорт хранится только
  как SHA-256-хеш, телефон маскируется на уровне триггера, аналитик получает
  данные через обезличивающее представление v_seller_risk_anon без ПДн.
- **Коммерческая тайна:** inn, revenue, net_profit, appraisal_value, amount,
  rate_pct, pledged_value, адреса складов, платежи. Доступ только у комитета и админа.
- **Открытые данные:** title, price, average_rating, rating_number, категории,
  rating и review_ts из Amazon, статусы договоров.

## 5. Обоснование типов и нормализация

- review вынесена в отдельную партицированную по месяцам таблицу (47+ млн строк):
  BRIN по review_ts, B-tree по parent_asin.
- Категории нормализованы в справочник + связующую таблицу (устранение
  повторяющихся групп в meta.categories).
- Выручка не хранится в договоре: financials и sales_estimate — отдельные сущности,
  триггер trg_loan_limit сверяет amount с financials.revenue прошлого года.
- price NUMERIC(12,2), а не FLOAT: денежные расчёты без ошибок округления.
- timestamp из источника (epoch ms) конвертируется в TIMESTAMPTZ при загрузке.