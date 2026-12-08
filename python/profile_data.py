"""
Этап 1 / Этап 6. Профилирование скачанной подвыборки в pandas.

Считаем: количество строк, пропуски, дубли по ключам, диапазон дат,
распределение рейтингов, число уникальных продавцов, долю товаров с ценой.

Запуск:
    python python/profile_data.py
Результат:
    docs/analysis/profiling.md
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
OUT_FILE = PROJECT_ROOT / "docs" / "analysis" / "profiling.md"

CHUNK = 200_000          # читаем потоково, чтобы не съесть всю память
SAMPLE_ROWS = 3_000_000  # дубли и уникальность считаем на выборке (см. отчёт)
META_COLS = ["parent_asin", "title", "store", "price",
             "categories", "average_rating", "rating_number"]


def md_table(headers: list[str], rows: list[list]) -> str:
    """Простая markdown-таблица без сторонних зависимостей."""
    out = ["| " + " | ".join(headers) + " |",
           "| " + " | ".join("---" for _ in headers) + " |"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def to_dt(series: pd.Series) -> pd.Series:
    """Amazon хранит время как epoch: миллисекунды или секунды — определяем сами."""
    num = pd.to_numeric(series, errors="coerce")
    unit = "ms" if num.dropna().median() > 1e11 else "s"
    return pd.to_datetime(num, unit=unit, errors="coerce", utc=True)


def clean_price(series: pd.Series) -> pd.Series:
    """Цена может прийти числом, строкой '$19.99' или пропуском — приводим к числу."""
    return pd.to_numeric(
        series.astype(str).str.replace(r"[$,\s]", "", regex=True),
        errors="coerce")


def profile_meta(path: Path) -> dict:
    rows = 0
    nulls: dict[str, int] = {}
    asins: set[str] = set()
    stores: set[str] = set()
    dup_asin = 0
    price_ok = 0
    seen_cols = None

    for chunk in pd.read_json(path, lines=True, chunksize=CHUNK):
        seen_cols = seen_cols if seen_cols is not None else list(chunk.columns)
        cols = [c for c in META_COLS if c in chunk.columns]
        chunk = chunk[cols]
        rows += len(chunk)
        for col in cols:
            nulls[col] = nulls.get(col, 0) + int(chunk[col].isna().sum())

        # дубли товара по естественному ключу parent_asin (внутри чанка и между чанками)
        keys = chunk["parent_asin"].dropna().astype(str)
        dup_asin += int(keys.duplicated().sum()) + int(keys.isin(asins).sum())
        asins.update(keys)
        stores.update(chunk["store"].dropna().astype(str))
        price_ok += int(clean_price(chunk["price"]).notna().sum())

    return {"rows": rows, "nulls": nulls, "uniq_asin": len(asins),
            "uniq_store": len(stores), "dup_asin": dup_asin,
            "price_ok": price_ok, "cols": seen_cols}


def profile_reviews(path: Path) -> dict:
    rows = 0
    nulls: dict[str, int] = {}
    ratings: dict[float, int] = {}
    ts_min = ts_max = None
    sample: list[pd.DataFrame] = []
    sampled = 0
    seen_cols = None

    reader = (pd.read_csv(path, chunksize=CHUNK) if path.suffix == ".csv"
              else pd.read_json(path, lines=True, chunksize=CHUNK))

    for chunk in reader:
        seen_cols = seen_cols if seen_cols is not None else list(chunk.columns)
        chunk = chunk.rename(columns={"item_id": "parent_asin"})  # в разных версиях датасета товар зовётся по-разному
        rows += len(chunk)
        for col in chunk.columns:
            nulls[col] = nulls.get(col, 0) + int(chunk[col].isna().sum())

        if "rating" in chunk:
            for value, cnt in chunk["rating"].value_counts(dropna=False).items():
                ratings[value] = ratings.get(value, 0) + int(cnt)

        if "timestamp" in chunk:
            ts = to_dt(chunk["timestamp"])
            lo, hi = ts.min(), ts.max()
            ts_min = lo if ts_min is None else min(ts_min, lo)
            ts_max = hi if ts_max is None else max(ts_max, hi)

        if sampled < SAMPLE_ROWS:
            take = min(SAMPLE_ROWS - sampled, len(chunk))
            key_cols = [c for c in ("user_id", "parent_asin") if c in chunk.columns]
            sample.append(chunk.head(take)[key_cols])
            sampled += take

    df = pd.concat(sample, ignore_index=True) if sample else pd.DataFrame()
    keys = [c for c in ("user_id", "parent_asin") if c in df.columns]
    dup = int(df.duplicated(subset=keys).sum()) if keys else 0

    return {"rows": rows, "nulls": nulls, "ratings": ratings,
            "ts_min": ts_min, "ts_max": ts_max, "sampled": sampled,
            "dup_keys": dup, "key_cols": keys,
            "uniq_user": int(df["user_id"].nunique()) if "user_id" in df.columns else None,
            "uniq_asin": int(df["parent_asin"].nunique()) if "parent_asin" in df.columns else None,
            "cols": seen_cols}


def main() -> None:
    manifest = json.loads((RAW_DIR / "manifest.json").read_text(encoding="utf-8"))
    meta_path = PROJECT_ROOT / manifest["meta_file"]
    reviews_path = PROJECT_ROOT / manifest["reviews_file"]

    print("Профилирую товары ...")
    m = profile_meta(meta_path)
    print("Профилирую отзывы (несколько минут, это нормально) ...")
    r = profile_reviews(reviews_path)

    total = m["rows"] + r["rows"]
    parts = [
        "# Профилирование данных (Этап 0 / Этап 1 / Этап 6)",
        f"Источник: {manifest['source']}",
        f"Категория: **{manifest['category']}**, скачано: {manifest['downloaded_at']}",
        f"\n**Всего строк в подвыборке: {total}** "
        f"(требование задания — не менее 1 000 000: "
        f"{'выполнено' if total >= 1_000_000 else 'НЕ выполнено'}).",
        "\n## 1. Товары (метаданные)",
        f"Колонки источника: {', '.join(map(str, m['cols']))}",
        md_table(["Показатель", "Значение"], [
            ["Строк", m["rows"]],
            ["Уникальных parent_asin", m["uniq_asin"]],
            ["Дублей по parent_asin", m["dup_asin"]],
            ["Уникальных продавцов (store)", m["uniq_store"]],
            ["Цена приводится к числу", f"{m['price_ok']} из {m['rows']}"],
        ]),
        "\n### Пропуски по полям товаров",
        md_table(["Поле", "Пропусков", "Доля, %"], [
            [c, n, round(100 * n / max(m["rows"], 1), 2)] for c, n in m["nulls"].items()
        ]),
        "\n## 2. Отзывы / оценки",
        f"Колонки источника: {', '.join(map(str, r['cols']))}",
        md_table(["Показатель", "Значение"], [
            ["Строк", r["rows"]],
            ["Диапазон дат", f"{r['ts_min']} — {r['ts_max']}"],
            ["Проверено на дубли (выборка)", r["sampled"]],
            ["Дублей по " + "+".join(r["key_cols"]), r["dup_keys"]],
            ["Уникальных user_id (на выборке)", r["uniq_user"]],
            ["Уникальных parent_asin (на выборке)", r["uniq_asin"]],
        ]),
        "\n### Распределение рейтингов",
        md_table(["Рейтинг", "Количество"],
                 sorted(r["ratings"].items(), key=lambda x: str(x[0]))),
        "\n### Пропуски по полям отзывов",
        md_table(["Поле", "Пропусков", "Доля, %"], [
            [c, n, round(100 * n / max(r["rows"], 1), 2)] for c, n in r["nulls"].items()
        ]),
        "\n## 3. Выводы для проектирования схемы",
        "- `parent_asin` — естественный ключ товара (VARCHAR(10)), требует UNIQUE.\n"
        "- `rating` — целое 1..5 → SMALLINT + CHECK (rating BETWEEN 1 AND 5).\n"
        "- `timestamp` — epoch → TIMESTAMPTZ; таблица отзывов партицируется по месяцам.\n"
        "- `price` — приходит строкой/с пропусками → NUMERIC(12,2) NULL, загрузка через staging.\n"
        "- `store` — источник сущности «продавец» (заёмщик); требует нормализации.\n"
        "- Дубли и пропуски фиксируются в отчёте о качестве данных (этап 6).",
    ]

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text("\n".join(parts), encoding="utf-8")
    print(f"\nГотово: {OUT_FILE}")
    print(f"Всего строк: {total}")


if __name__ == "__main__":
    main()