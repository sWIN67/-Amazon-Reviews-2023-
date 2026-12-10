# Матрица доступа и требования к защите данных (Этап 2)

## 1. Роли и их функции

| Роль | Функции в системе |
|---|---|
| credit_operator | Ввод кредитных договоров, залогов, партий товара, платежей; регистрация поручителей (вносит ПДн, но не читает их повторно в открытом виде) |
| credit_analyst | Подготовка риск-оценки: читает только обезличенные витрины и открытые данные; не видит ПДн и реквизиты договоров |
| loan_committee | Утверждение договоров: видит всё, включая ПДн (основание — решение по кредиту); меняет только статус договора; фиксирует оценку риска |
| db_admin | Обслуживание: роли, бэкапы, индексы, статистика; полный доступ, все действия попадают в аудит |
| auditor | Контроль: читает только audit_log, не имеет доступа к бизнес-данным |

## 2. Матрица доступа

| Сущность | Категория данных | Роль | Разрешённые операции | Запрещённые операции | Основание ограничения |
|---|---|---|---|---|---|
| product, category, product_category, review, customer | открытые / обезличенные | все роли | SELECT | INSERT/UPDATE/DELETE (загрузка только через ETL) | открытые данные источника; целостность ETL |
| seller (без contact_email) | открытые + КТ (inn) | operator, committee | SELECT | DELETE | бизнес-правило: реестр заёмщиков неудаляем |
| seller.contact_email | ПДн (ИП) | committee, db_admin | SELECT | analyst: SELECT | 152-ФЗ, минимизация: аналитику контакт не нужен |
| financials, sales_estimate | коммерческая тайна | committee, operator | SELECT | analyst: SELECT (видит агрегаты в mv_seller_risk) | режим коммерческой тайны |
| loan_contract | коммерческая тайна | operator: SELECT/INSERT/UPDATE; committee: SELECT + UPDATE(status) | по роли | DELETE всем; analyst: всё | договор нельзя удалить, только закрыть; колоночный GRANT на status |
| collateral, stock_batch, warehouse | коммерческая тайна | operator: SELECT/INSERT/UPDATE; committee: SELECT | по роли | DELETE; analyst: всё | залоговая масса — КТ |
| payment | коммерческая тайна | operator: SELECT/INSERT/UPDATE | по роли | DELETE; analyst: всё | платёжная дисциплина — КТ |
| guarantor (full_name, passport_hash, phone_masked) | ПДн (152-ФЗ) | operator: INSERT; committee: SELECT | по роли | analyst: всё; UPDATE/DELETE всем кроме db_admin | 152-ФЗ: минимизация и неизменность записей поручителей |
| v_guarantor_anon | обезличенные | analyst, operator, committee | SELECT | запись (VIEW только для чтения) | обезличенная проекция ПДн |
| mv_seller_risk | обезличенные агрегаты | analyst, committee, operator | SELECT (REFRESH у db_admin) | INSERT/UPDATE/DELETE | витрина обновляется только REFRESH |
| risk_assessment | коммерческая тайна | committee: INSERT/SELECT; analyst: SELECT | по роли | UPDATE/DELETE | оценка риска неизменна (новые строки вместо правок) |
| audit_log | журнал (содержит ПДн/КТ) | auditor, db_admin: SELECT | SELECT | INSERT/UPDATE/DELETE всем кроме триггера | неизменяемость журнала — основа доказательности |

## 3. Требования к защите данных

**Обезличивание при выгрузке для аналитиков:**
- full_name → псевдоним «Поручитель #id» (VIEW v_guarantor_anon);
- паспорт: хранится только SHA-256-хеш, в выгрузки не попадает вовсе;
- телефон: маска +7 *** ***-**-NN на входе;
- contact_email и inn не входят в mv_seller_risk;
- выгрузка db_access.py выполняется ТОЛЬКО из mv_seller_risk и v_guarantor_anon.

**Журналирование:**
- триггер AFTER INSERT/UPDATE/DELETE на guarantor, seller, financials,
  loan_contract, collateral, payment пишет в audit_log:
  кто (current_user), когда (now()), таблица, операция, old/new в JSONB;
- на уровне СУБД: log_connections, log_statement=ddl.

**Шифрование:**
- соединения: TLS (sslmode=require в боевом контуре);
- паспортные данные: необратимый SHA-256 (соль на уровне приложения);
- бэкапы: шифрование архива (gpg); том БД — на шифрованном диске.

**Резервное копирование и сроки хранения:**
- ежедневно pg_dump, еженедельно полный бэкап тома;
- проверка восстановления — ежемесячно на тестовом контейнере;
- ПДн поручителей: до закрытия договора + 5 лет, затем уничтожение по акту;
- audit_log: не менее 3 лет;
- открытые данные Amazon: без ограничений (лицензия источника).

## 4. Проект ролей PostgreSQL (реализация в roles.sql, этап 5)

- GRANT USAGE ON SCHEMA credit — всем ролям (без USAGE не работает ни один SELECT).
- credit_analyst: GRANT SELECT ON mv_seller_risk, v_guarantor_anon, product, category,
  product_category, review, customer, sales_estimate; REVOKE ALL ON guarantor,
  financials, loan_contract, collateral, payment FROM credit_analyst.
- credit_operator: GRANT SELECT, INSERT, UPDATE ON loan_contract, collateral,
  stock_batch, warehouse, payment; GRANT INSERT ON guarantor; GRANT SELECT ON seller.
- loan_committee: GRANT SELECT ON ALL TABLES; GRANT UPDATE (status) ON loan_contract
  (колоночная привилегия); GRANT INSERT ON risk_assessment.
- db_admin: GRANT ALL ON ALL TABLES/SEQUENCES; обслуживание.
- auditor: GRANT SELECT ON audit_log.
- REVOKE ALL ON ALL TABLES FROM PUBLIC — доступ только по явному GRANT.

Обоснование: принцип минимальных привилегий + минимизация ПДн (152-ФЗ): аналитик
получает данные через обезличенные представления, КТ закрыта от аналитика,
ПДн — от всех, кроме комитета и оператора на ввод; журнал неизменяем.