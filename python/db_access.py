"""
db_access.py — Этап 6. Программный доступ к БД.

Закрывает требования этапа:
  1. подключение через psycopg;
  2. параметризованный SELECT по идентификатору заёмщика;
  3. транзакция с обработкой ошибок и откатом (демонстрация триггера лимита);
  4. выгрузка MATERIALIZED VIEW в pandas DataFrame и сохранение в CSV;
  5. batch-загрузка (оценка риска по всем договорам пачками по 1000 строк);
  6. проверка качества данных: строки, пропуски, дубли по ключевым полям;
  7. паттерн «переливка»: пересчёт sales_estimate через staging-таблицу
     с атомарной подменой в одной транзакции.

Запуск: python python/db_access.py
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import psycopg
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPORTS = PROJECT_ROOT / "exports"
BATCH = 1000


def connect(role: str | None = None):
    """Подключение: по умолчанию суперпользователь из .env,
    либо указанная роль (для демонстрации разграничения доступа)."""
    ROLE_PASSWORDS = {
        "credit_analyst": "analyst_demo",
        "credit_operator": "operator_demo",
        "loan_committee": "committee_demo",
        "db_admin": "admin_demo",
        "auditor": "auditor_demo",
    }
    load_dotenv(PROJECT_ROOT / ".env")
    params = dict(
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", 5433)),
        dbname=os.getenv("PGDATABASE", "marketplace_credit"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD", "postgres"),
    )
    if role:
        params["user"] = role
        params["password"] = ROLE_PASSWORDS[role]
    conn = psycopg.connect(**params)
    conn.execute("SET search_path TO credit, staging, public")
    return conn


def seller_report(conn, seller_id: int) -> None:
    """2. Параметризованный SELECT по идентификатору заёмщика."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT s.seller_name, s.legal_form, f.year, f.revenue, f.net_profit,
                   m.total_loans, m.debt_to_revenue, m.risk_level
            FROM credit.seller s
            LEFT JOIN credit.financials f    ON f.seller_id = s.seller_id
            LEFT JOIN credit.mv_seller_risk m ON m.seller_id = s.seller_id
            WHERE s.seller_id = %s
            ORDER BY f.year
            """,
            (seller_id,),
        )
        rows = cur.fetchall()
    print(f"\n=== Отчёт по заёмщику seller_id={seller_id} ===")
    for r in rows:
        print(" ", r)


def demo_transaction(conn) -> None:
    """3. Транзакция с откатом: первая операция нарушает триггер лимита,
    вторая — успешное обновление внутри транзакции."""
    with conn.cursor() as cur:
        try:
            cur.execute(
                """
                INSERT INTO credit.loan_contract
                    (seller_id, amount, rate_pct, issued_at, term_months)
                VALUES ((SELECT seller_id FROM credit.financials LIMIT 1),
                        999999999, 15, DATE '2024-05-01', 12)
                """)
            conn.commit()
            print("НЕОЖИДАННО: триггер не сработал!")
        except psycopg.errors.RaiseException as e:
            conn.rollback()   # откат при исключении
            print("\n=== Транзакция с откатом ===")
            print("  откат после ошибки триггера:", e.diag.message_primary)

        cur.execute(
            """
            UPDATE credit.payment
               SET status = 'PAID', paid_date = due_date
             WHERE status = 'OVERDUE' AND due_date < DATE '2024-01-01'
            RETURNING payment_id
            """)
        updated = cur.fetchall()
        conn.commit()
        print(f"  успешная транзакция: закрыто просрочек = {len(updated)}")


def export_mv_to_csv(conn) -> Path:
    """4. Выгрузка витрины в pandas и CSV (под ролью аналитика!)."""
    df = pd.read_sql("SELECT * FROM credit.mv_seller_risk", conn)
    EXPORTS.mkdir(exist_ok=True)
    out = EXPORTS / "mv_seller_risk.csv"
    df.to_csv(out, index=False, encoding="utf-8")
    print(f"\n=== Выгрузка витрины ===\n  строк: {len(df)}, файл: {out}")
    return out


def batch_risk_assessment(conn) -> int:
    """5. Batch-загрузка: оценка риска функцией fn_risk_level, вставка пачками."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM credit.risk_assessment")  # идемпотентность
        cur.execute("SELECT DISTINCT seller_id FROM credit.loan_contract")
        sellers = [r[0] for r in cur.fetchall()]
        risk: dict[int, tuple] = {}
        for sid in sellers:
            cur.execute("SELECT * FROM credit.fn_risk_level(%s)", (sid,))
            row = cur.fetchone()
            risk[sid] = (row[1], row[2])
        cur.execute("SELECT contract_id, seller_id FROM credit.loan_contract")
        rows = [(cid, risk[sid][1], risk[sid][0]) for cid, sid in cur.fetchall()]
        for i in range(0, len(rows), BATCH):
            cur.executemany(
                "INSERT INTO credit.risk_assessment (contract_id, risk_level, debt_to_revenue)"
                " VALUES (%s, %s, %s)", rows[i:i + BATCH])
        conn.commit()
    print(f"\n=== Batch-загрузка risk_assessment ===\n  строк: {len(rows)}")
    return len(rows)


def quality_checks(conn) -> None:
    """6. Проверка качества: строки, пропуски, дубли по ключевым полям."""
    checks = [
        ("product", "SELECT count(*) FROM credit.product",
         "SELECT count(*) FROM credit.product WHERE price IS NULL",
         "SELECT count(*) FROM (SELECT parent_asin FROM credit.product"
         " GROUP BY 1 HAVING count(*) > 1) d"),
        ("review", "SELECT count(*) FROM credit.review",
         "SELECT count(*) FROM credit.review WHERE rating IS NULL",
         "SELECT count(*) FROM (SELECT user_id, parent_asin, review_ts"
         " FROM credit.review GROUP BY 1,2,3 HAVING count(*) > 1) d"),
        ("loan_contract", "SELECT count(*) FROM credit.loan_contract",
         "SELECT count(*) FROM credit.loan_contract WHERE amount IS NULL",
         "SELECT count(*) FROM (SELECT contract_id FROM credit.loan_contract"
         " GROUP BY 1 HAVING count(*) > 1) d"),
    ]
    print("\n=== Проверка качества данных ===")
    with conn.cursor() as cur:
        for name, q_cnt, q_null, q_dup in checks:
            cur.execute(q_cnt);  cnt = cur.fetchone()[0]
            cur.execute(q_null); nul = cur.fetchone()[0]
            cur.execute(q_dup);  dup = cur.fetchone()[0]
            print(f"  {name:14s} строк={cnt:>9d} пропусков={nul:>7d} дублей={dup}")


def reload_sales_estimate(conn) -> None:
    """7. Паттерн «переливка»: пересчёт в staging-таблице, затем атомарная
    подмена целевой таблицы в ОДНОЙ транзакции."""
    with conn.cursor() as cur:
        cur.execute("CREATE SCHEMA IF NOT EXISTS staging")
        cur.execute("DROP TABLE IF EXISTS staging.sales_estimate_new")
        cur.execute("""
            CREATE UNLOGGED TABLE staging.sales_estimate_new (
                seller_id BIGINT NOT NULL, month DATE NOT NULL,
                units_estimated INTEGER NOT NULL, revenue_estimated NUMERIC(14,2) NOT NULL)""")
        cur.execute("""
            INSERT INTO staging.sales_estimate_new
            SELECT p.seller_id, date_trunc('month', r.review_ts)::date, count(*),
                   sum(coalesce(p.price, 0)) * 10
            FROM credit.review r JOIN credit.product p USING (parent_asin)
            WHERE r.review_ts >= DATE '2022-01-01' AND p.seller_id IS NOT NULL
            GROUP BY 1, 2""")
        cur.execute("TRUNCATE credit.sales_estimate")
        cur.execute("INSERT INTO credit.sales_estimate SELECT * FROM staging.sales_estimate_new")
        cur.execute("DROP TABLE staging.sales_estimate_new")
    conn.commit()
    print("\n=== Переливка sales_estimate через staging ===\n  готово (атомарно)")


def main() -> None:
    admin = connect()
    with admin.cursor() as cur:
        cur.execute("SELECT seller_id FROM credit.financials ORDER BY revenue DESC LIMIT 1")
        top_seller = cur.fetchone()[0]

    seller_report(admin, top_seller)
    demo_transaction(admin)
    batch_risk_assessment(admin)
    quality_checks(admin)
    reload_sales_estimate(admin)
    admin.close()

    analyst = connect(role="credit_analyst")   # выгрузка только под ролью аналитика
    export_mv_to_csv(analyst)
    analyst.close()
    print("\nВсе пункты этапа 6 выполнены.")


if __name__ == "__main__":
    main()