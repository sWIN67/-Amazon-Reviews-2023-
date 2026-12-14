"""
explain_bench.py — Этап 7: EXPLAIN ANALYZE до/после создания индексов.
Методика: перед каждой фазой контейнер перезапускается (чистый shared_buffers),
в начале фазы вызывается pg_stat_statements_reset().
Запуск:
  docker restart marketplace_credit_db
  python python/explain_bench.py --phase before
  docker restart marketplace_credit_db
  python python/explain_bench.py --phase after
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs" / "analysis" / "explain_results.json"
OUT = ROOT / "docs" / "analysis" / "explain_results.md"

QUERIES = [
    ("Q3 категории с негативом (JOIN+GROUP BY по review)",
     "idx_review_ts_brin (BRIN по дате)",
     "DROP INDEX IF EXISTS credit.idx_review_ts_brin",
     "CREATE INDEX idx_review_ts_brin ON credit.review USING BRIN (review_ts)",
     """SELECT cat.category_name, count(*) AS reviews_cnt,
               round(avg(r.rating),2) AS avg_rating,
               count(*) FILTER (WHERE r.rating <= 2) AS negative_cnt
        FROM credit.review r
        JOIN credit.product p ON p.parent_asin = r.parent_asin
        JOIN credit.product_category pc ON pc.product_asin = p.parent_asin
        JOIN credit.category cat ON cat.category_id = pc.category_id
        WHERE r.review_ts >= DATE '2022-01-01'
        GROUP BY cat.category_name HAVING count(*) >= 1000
        ORDER BY negative_cnt DESC LIMIT 20"""),
    ("Q6 динамика отзывов продавца (партиции + B-tree)",
     "idx_product_seller (B-tree)",
     "DROP INDEX IF EXISTS credit.idx_product_seller",
     "CREATE INDEX idx_product_seller ON credit.product (seller_id)",
     """SELECT date_trunc('month', r.review_ts)::date AS month, count(*) AS reviews_cnt,
               round(avg(r.rating),2) AS avg_rating
        FROM credit.review r JOIN credit.product p ON p.parent_asin = r.parent_asin
        WHERE p.seller_id = 16 GROUP BY 1 ORDER BY 1"""),
    ("Q7 полнотекстовый поиск названия (GIN)",
     "idx_product_title_gin (GIN)",
     "DROP INDEX IF EXISTS credit.idx_product_title_gin",
     "CREATE INDEX idx_product_title_gin ON credit.product USING GIN (to_tsvector('simple', title))",
     """SELECT parent_asin, title, price FROM credit.product
        WHERE to_tsvector('simple', title) @@ plainto_tsquery('simple', 'plush dinosaur')
        LIMIT 20"""),
    ("Q1 ТОП-5 по прибыли (CTE+JOIN платежей)",
     "idx_payment_contract (B-tree)",
     "DROP INDEX IF EXISTS credit.idx_payment_contract",
     "CREATE INDEX idx_payment_contract ON credit.payment (contract_id)",
     """WITH ly AS (SELECT max(year) y FROM credit.financials),
        profit AS (SELECT f.seller_id, f.net_profit
                   FROM credit.financials f JOIN ly ON f.year = ly.y),
        debt AS (SELECT lc.seller_id,
                        sum(p.amount) FILTER (WHERE p.paid_date IS NULL) od
                 FROM credit.loan_contract lc
                 JOIN credit.payment p ON p.contract_id = lc.contract_id
                 GROUP BY lc.seller_id)
        SELECT s.seller_name, pr.net_profit, coalesce(d.od, 0) od
        FROM profit pr JOIN credit.seller s ON s.seller_id = pr.seller_id
        LEFT JOIN debt d ON d.seller_id = pr.seller_id
        ORDER BY pr.net_profit DESC LIMIT 5"""),
    ("Q2 залог < 80% (оконные функции)",
     "idx_collateral_contract (B-tree)",
     "DROP INDEX IF EXISTS credit.idx_collateral_contract",
     "CREATE INDEX idx_collateral_contract ON credit.collateral (contract_id)",
     """SELECT contract_id, amount, pledged_total, coverage_pct FROM (
          SELECT lc.contract_id, lc.amount,
                 sum(c.pledged_value) OVER w AS pledged_total,
                 round(100.0 * sum(c.pledged_value) OVER w / lc.amount, 1) AS coverage_pct,
                 row_number() OVER (PARTITION BY lc.contract_id
                                    ORDER BY c.collateral_id) rn
          FROM credit.loan_contract lc
          JOIN credit.collateral c ON c.contract_id = lc.contract_id
          WINDOW w AS (PARTITION BY lc.contract_id)) t
        WHERE rn = 1 AND pledged_total < 0.8 * amount
        ORDER BY coverage_pct LIMIT 50"""),
]

SCANS = ["Seq Scan", "Index Only Scan", "Index Scan",
         "Bitmap Heap Scan", "Bitmap Index Scan"]


def connect():
    load_dotenv(ROOT / ".env")
    conn = psycopg.connect(
        host=os.getenv("PGHOST", "localhost"),
        port=int(os.getenv("PGPORT", 5433)),
        dbname=os.getenv("PGDATABASE", "marketplace_credit"),
        user=os.getenv("PGUSER", "postgres"),
        password=os.getenv("PGPASSWORD", "postgres"))
    conn.execute("SET search_path TO credit, public")
    return conn


def measure(cur, sql):
    cur.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql)
    plan = [r[0] for r in cur.fetchall()]
    text = "\n".join(plan)
    m = re.search(r"Execution Time:\s+([\d.]+) ms", text)
    time_ms = float(m.group(1)) if m else -1.0
    scans = [s for s in SCANS if s in text]
    buffers = next((l.strip() for l in plan if "Buffers:" in l), "")
    return time_ms, scans, buffers, text


def run(phase: str) -> None:
    conn = connect()
    with conn.cursor() as cur:
        cur.execute("SELECT pg_stat_statements_reset()")
        conn.commit()
        results = []
        for name, idx, drop_ddl, create_ddl, q in QUERIES:
            if phase == "before":
                cur.execute(drop_ddl)
            else:
                cur.execute(create_ddl)
                cur.execute("ANALYZE")
            conn.commit()
            t, scans, buffers, text = measure(cur, q)
            results.append({"name": name, "index": idx, "phase": phase,
                            "time_ms": t, "scans": scans,
                            "buffers": buffers, "plan": text})
            print(f"[{phase}] {name}: {t:.1f} ms, scans={scans}", flush=True)
    conn.close()

    store = json.loads(RES.read_text(encoding="utf-8")) if RES.exists() else {}
    for r in results:
        store.setdefault(r["name"], {})[r["phase"]] = r
    RES.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    if phase == "after":
        write_md(store)


def write_md(store: dict) -> None:
    lines = ["# EXPLAIN ANALYZE: до и после создания индексов (Этап 7)", "",
             "Методика: перед каждой фазой контейнер перезапускался",
             "(чистый shared_buffers), в начале фазы — pg_stat_statements_reset().", "",
             "| Запрос | Индекс | Время до (ms) | Время после (ms) | Тип сканирования до/после |",
             "| --- | --- | --- | --- | --- |"]
    for name, idx, *_ in QUERIES:
        e = store.get(name, {})
        b, a = e.get("before", {}), e.get("after", {})
        lines.append(
            f"| {name} | {idx} | {b.get('time_ms', '-')} | {a.get('time_ms', '-')} | "
            f"{'/'.join(b.get('scans', [])) or '-'} → {'/'.join(a.get('scans', [])) or '-'} |")
    lines += ["", "## Полные планы выполнения", ""]
    for name, idx, *_ in QUERIES:
        e = store.get(name, {})
        for ph in ("before", "after"):
            if ph in e:
                lines += [f"### {name} — фаза {ph}",
                          f"Buffers: {e[ph]['buffers']}", "```", e[ph]["plan"], "```", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("Сохранено:", OUT)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=("before", "after"), required=True)
    args = ap.parse_args()
    run(args.phase)


if __name__ == "__main__":
    main()