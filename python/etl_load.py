"""
ETL v4: загрузка реальных данных Amazon Reviews 2023 (Toys_and_Games)
+ генерация синтетических кредитных сущностей (random_state=42).

v4: исправлены кортежи синтетики (id складов/договоров/партий),
    добавлен флаг --start-step для продолжения с нужного шага.

Запуск:  python python/etl_load.py [--start-step 3]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
from datetime import date, timedelta
from pathlib import Path

import psycopg
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
SEED = 42
BORROWERS = 5000


def connect():
    load_dotenv(PROJECT_ROOT / ".env")
    return psycopg.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", 5433)),
        dbname=os.getenv("PGDATABASE", "marketplace_credit"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD", "postgres"),
        autocommit=False,
    )


def clean_price(value) -> float | None:
    if value is None:
        return None
    s = str(value).replace("$", "").replace(",", "").strip()
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def step1_meta(cur) -> None:
    manifest = json.loads((RAW_DIR / "manifest.json").read_text(encoding="utf-8"))
    meta_path = PROJECT_ROOT / manifest["meta_file"]

    sellers: dict[str, int] = {}
    categories: dict[str, int] = {}
    cat_parent: dict[str, str | None] = {}
    products: list[tuple] = []
    prod_cats: list[tuple] = []
    n = 0

    with open(meta_path, encoding="utf-8") as fh:
        for line in fh:
            obj = json.loads(line)
            asin = obj.get("parent_asin")
            if not asin:
                continue
            store = obj.get("store") or "Unknown Store"
            if store not in sellers:
                sellers[store] = len(sellers) + 1
            products.append((
                asin, sellers[store], obj.get("title") or "Untitled",
                clean_price(obj.get("price")),
                float(obj.get("average_rating") or 0),
                int(obj.get("rating_number") or 0),
                obj.get("main_category") or "Toys_and_Games",
            ))
            local: set[str] = set()
            raw_cats = obj.get("categories") or []
            paths = raw_cats if raw_cats and isinstance(raw_cats[0], list) else [raw_cats]
            for path in paths:
                prev = None
                for name in path:
                    if not isinstance(name, str) or not name:
                        continue
                    if name not in categories:
                        categories[name] = len(categories) + 1
                        cat_parent[name] = prev
                    if name not in local:
                        local.add(name)
                        prod_cats.append((asin, categories[name]))
                    prev = name
            n += 1
            if n % 200000 == 0:
                print(f"  meta: обработано {n} товаров ...", flush=True)

    cur.executemany(
        "INSERT INTO credit.seller (seller_id, seller_name, legal_form, inn, contact_email)"
        " OVERRIDING SYSTEM VALUE VALUES (%s, %s, %s, %s, %s)",
        [(sid, name,
          "ИП" if sid % 3 == 0 else "ООО",
          str(7700000000 + sid) if sid % 3 else str(770000000000 + sid),
          f"owner{sid}@example.com" if sid % 3 == 0 else None)
         for name, sid in sellers.items()],
    )
    cur.executemany(
        "INSERT INTO credit.category (category_id, category_name, parent_category_id)"
        " OVERRIDING SYSTEM VALUE VALUES (%s, %s, %s)",
        [(cid, name, categories[cat_parent[name]] if cat_parent[name] else None)
         for name, cid in categories.items()],
    )
    with cur.copy("COPY credit.product (parent_asin, seller_id, title, price,"
                  " average_rating, rating_number, main_category) FROM STDIN") as cp:
        for row in products:
            cp.write_row(row)
    print(f"  product: {len(products)} строк скопировано", flush=True)
    with cur.copy("COPY credit.product_category (product_asin, category_id) FROM STDIN") as cc:
        for row in prod_cats:
            cc.write_row(row)
    print(f"  seller={len(sellers)}, category={len(categories)},"
          f" product_category={len(prod_cats)}", flush=True)


def step2_reviews(cur) -> None:
    manifest = json.loads((RAW_DIR / "manifest.json").read_text(encoding="utf-8"))
    csv_path = PROJECT_ROOT / manifest["reviews_file"]

    cur.execute("CREATE SCHEMA IF NOT EXISTS staging")
    cur.execute("DROP TABLE IF EXISTS staging.review_raw")
    cur.execute("""
        CREATE UNLOGGED TABLE staging.review_raw (
            user_id     TEXT         NOT NULL,
            parent_asin TEXT         NOT NULL,
            rating      NUMERIC(2,1) NOT NULL,
            ts_ms       BIGINT       NOT NULL)""")

    with cur.copy("COPY staging.review_raw (user_id, parent_asin, rating, ts_ms)"
                  " FROM STDIN") as cp:
        with open(csv_path, newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            next(reader)
            for row in reader:
                cp.write_row((row[0], row[1], row[2], int(row[3])))
    print("  staging: отзывы скопированы, переливка ...", flush=True)

    cur.execute("INSERT INTO credit.customer (user_id)"
                " SELECT DISTINCT user_id FROM staging.review_raw")
    cur.execute("""
        INSERT INTO credit.review (user_id, parent_asin, rating, review_ts)
        SELECT r.user_id, r.parent_asin, r.rating, to_timestamp(r.ts_ms / 1000.0)
        FROM staging.review_raw r
        WHERE EXISTS (SELECT 1 FROM credit.product p
                      WHERE p.parent_asin = r.parent_asin)""")
    cur.execute("DROP TABLE staging.review_raw")
    print("  customer + review загружены через staging", flush=True)


def step3_synthetic(cur) -> None:
    rnd = random.Random(SEED)

    borrowers = [r[0] for r in cur.execute(
        "SELECT seller_id FROM credit.product GROUP BY 1"
        " ORDER BY count(*) DESC LIMIT %s", (BORROWERS,)).fetchall()]
    products_by_seller: dict[int, list[str]] = {}
    for sid, asin in cur.execute(
            "SELECT seller_id, parent_asin FROM credit.product"
            " WHERE seller_id = ANY(%s)", (borrowers,)).fetchall():
        products_by_seller.setdefault(sid, []).append(asin)

    revenue: dict[int, float] = {
        sid: round(len(products_by_seller[sid]) * rnd.uniform(800, 2500), 2)
        for sid in borrowers}

    cur.executemany(
        "INSERT INTO credit.financials (seller_id, year, revenue, net_profit)"
        " VALUES (%s, %s, %s, %s)",
        [(sid, year,
          round(revenue[sid] * (1 + 0.07 * (year - 2022)), 2),
          round(revenue[sid] * (1 + 0.07 * (year - 2022)) * rnd.uniform(-0.04, 0.22), 2))
         for sid in borrowers for year in (2022, 2023, 2024, 2025)],
    )

    wh_rows, batch_rows = [], []
    for sid in borrowers:
        for _ in range(rnd.randint(1, 2)):
            wid = len(wh_rows) + 1
            wh_rows.append((wid, sid, rnd.choice(["Newark", "Columbus", "Reno", "Austin"]),
                            f"{rnd.randint(1, 99)} Commerce Rd", rnd.randint(5000, 50000)))
            for _ in range(rnd.randint(2, 4)):
                received = date(2024, 1, 1) + timedelta(days=rnd.randint(0, 600))
                qty = rnd.randint(50, 5000)
                cost = round(rnd.uniform(3, 120), 2)
                batch_rows.append((
                    wid, rnd.choice(products_by_seller[sid]), qty, cost, received,
                    received + timedelta(days=rnd.randint(180, 900)) if rnd.random() < 0.3 else None))

    cur.executemany(
        "INSERT INTO credit.warehouse (warehouse_id, seller_id, city, address, capacity_units)"
        " OVERRIDING SYSTEM VALUE VALUES (%s, %s, %s, %s, %s)", wh_rows)
    cur.executemany(
        "INSERT INTO credit.stock_batch (batch_id, warehouse_id, product_asin, qty,"
        " unit_cost, received_at, expires_at, appraisal_value)"
        " OVERRIDING SYSTEM VALUE VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        [(i, b[0], b[1], b[2], b[3], b[4], b[5], round(b[2] * b[3] * 0.7, 2))
         for i, b in enumerate(batch_rows, start=1)],
    )

    contract_rows, collateral_rows, guarantor_rows, payment_rows = [], [], [], []
    cid = 0
    for sid in borrowers:
        for _ in range(rnd.randint(1, 2)):
            cid += 1
            issued = date(2023, 1, 1) + timedelta(days=rnd.randint(0, 900))
            amount = round(revenue[sid] * rnd.uniform(0.15, 0.49), 2)
            term = rnd.choice((6, 12, 18, 24, 36))
            contract_rows.append((cid, sid, amount, round(rnd.uniform(9, 21), 2), issued, term))
            n_coll = rnd.randint(1, 2)
            under = rnd.random() < 0.25          # ~25% договоров недообеспечены
            k = rnd.uniform(0.4, 0.75) if under else rnd.uniform(0.9, 1.5)
            for _ in range(n_coll):
                collateral_rows.append((cid, rnd.randint(1, len(batch_rows)),
                                        round(amount * k / n_coll, 2), rnd.randint(10, 60)))
            for g in range(rnd.randint(1, 2)):
                passport = f"{rnd.randint(1000, 9999)}{rnd.randint(100000, 999999)}"
                guarantor_rows.append((
                    cid, f"Поручителей {g + 1} И. И.",
                    hashlib.sha256(passport.encode()).hexdigest(),
                    f"+7 *** ***-**-{rnd.randint(10, 99)}",
                    rnd.choice(["учредитель", "супруг(а)", "партнёр"])))
            for m in range(term):
                due = issued + timedelta(days=30 * (m + 1))
                paid = due - timedelta(days=rnd.randint(-15, 25)) if rnd.random() < 0.8 else None
                payment_rows.append((cid, due, paid, round(amount * 0.09 / 12 * 1.12, 2),
                                     "PAID" if paid else ("OVERDUE" if due < date(2025, 1, 1)
                                                         else "SCHEDULED")))

    cur.executemany(
        "INSERT INTO credit.loan_contract (contract_id, seller_id, amount, rate_pct,"
        " issued_at, term_months) OVERRIDING SYSTEM VALUE VALUES (%s, %s, %s, %s, %s, %s)",
        contract_rows)
    cur.executemany(
        "INSERT INTO credit.collateral (contract_id, batch_id, pledged_value, discount_pct)"
        " VALUES (%s, %s, %s, %s)", collateral_rows)
    cur.executemany(
        "INSERT INTO credit.guarantor (contract_id, full_name, passport_hash, phone_masked,"
        " relationship) VALUES (%s, %s, %s, %s, %s)", guarantor_rows)
    cur.executemany(
        "INSERT INTO credit.payment (contract_id, due_date, paid_date, amount, status)"
        " VALUES (%s, %s, %s, %s, %s)", payment_rows)
    print(f"  contracts={len(contract_rows)}, collateral={len(collateral_rows)},"
          f" guarantors={len(guarantor_rows)}, payments={len(payment_rows)}", flush=True)


def step4_sales_estimate(cur) -> None:
    """Выручка по месяцам из реальных отзывов; идемпотентно (сначала TRUNCATE)."""
    cur.execute("TRUNCATE credit.sales_estimate")
    cur.execute("""
        INSERT INTO credit.sales_estimate (seller_id, month, units_estimated, revenue_estimated)
        SELECT p.seller_id, date_trunc('month', r.review_ts)::date, count(*),
               sum(coalesce(p.price, 0)) * 10
        FROM credit.review r JOIN credit.product p USING (parent_asin)
        WHERE r.review_ts >= DATE '2022-01-01' AND p.seller_id IS NOT NULL
        GROUP BY 1, 2""")
    print("  sales_estimate посчитана из реальных отзывов", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start-step", type=int, default=1, choices=(1, 2, 3, 4))
    args = ap.parse_args()

    with connect() as conn, conn.cursor() as cur:
        if args.start_step <= 1:
            print("Шаг 1: продавцы, товары, категории ...", flush=True)
            step1_meta(cur)
            conn.commit()
        if args.start_step <= 2:
            print("Шаг 2: покупатели и отзывы (staging) ...", flush=True)
            step2_reviews(cur)
            conn.commit()
        if args.start_step <= 3:
            print("Шаг 3: кредитная надстройка (seed=42) ...", flush=True)
            step3_synthetic(cur)
            conn.commit()
        if args.start_step <= 4:
            print("Шаг 4: sales_estimate ...", flush=True)
            step4_sales_estimate(cur)
            conn.commit()
        for row in cur.execute("""
            SELECT 'seller', count(*) FROM credit.seller UNION ALL
            SELECT 'product', count(*) FROM credit.product UNION ALL
            SELECT 'review', count(*) FROM credit.review UNION ALL
            SELECT 'loan_contract', count(*) FROM credit.loan_contract UNION ALL
            SELECT 'collateral', count(*) FROM credit.collateral UNION ALL
            SELECT 'payment', count(*) FROM credit.payment"""):
            print(" ", row[0], row[1])
    print("Готово.")


if __name__ == "__main__":
    main()