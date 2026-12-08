"""
Этап 0. Скачивание подвыборки Amazon Reviews 2023 (McAuley Lab, UCSD).

Полный датасет ~750 ГБ / 571 млн отзывов, поэтому берём ОДНУ категорию:
  1) метаданные товаров  -> сущности "товар", "продавец", "категория"
  2) оценки пользователей -> факт-таблица "отзыв/продажа" (миллионы строк)

Запуск:
    python python/download_data.py --list                       # какие файлы есть
    python python/download_data.py --category Toys_and_Games    # скачать
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from huggingface_hub import hf_hub_download, list_repo_files

REPO_ID = "McAuley-Lab/Amazon-Reviews-2023"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"


def pick_meta(files: list[str], category: str) -> str:
    """Метаданные товаров: raw/meta_categories/meta_<Category>.jsonl.gz"""
    found = [f for f in files if f.endswith(".jsonl.gz") and f"meta_{category}" in f]
    if not found:
        raise SystemExit(f"Не нашёл метаданные для {category}. Запусти с --list.")
    found.sort(key=lambda f: (0 if f.startswith("raw/") else 1, len(f)))
    return found[0]


def pick_reviews(files: list[str], category: str) -> str:
    """Оценки: сначала облегчённый rating_only CSV, иначе полный jsonl.gz."""
    csv = [f for f in files
           if f.endswith(".csv") and "rating_only" in f and category in f]
    if csv:
        csv.sort(key=lambda f: (0 if "5core" in f else 1, len(f)))
        return csv[0]
    heavy = [f for f in files
             if f.endswith(".jsonl.gz") and "review_categories" in f and category in f]
    if heavy:
        print("ВНИМАНИЕ: облегчённой версии нет, качаю полный файл (может быть большим).")
        return heavy[0]
    raise SystemExit(f"Не нашёл отзывы для {category}. Запусти с --list.")


def download(filename: str) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = Path(hf_hub_download(repo_id=REPO_ID, filename=filename,
                                repo_type="dataset", local_dir=str(RAW_DIR)))
    print(f"  OK  {filename}  ->  {path}  ({path.stat().st_size / 1024**2:.1f} МБ)")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description="Скачивание подвыборки Amazon Reviews 2023")
    ap.add_argument("--category", default="Toys_and_Games")
    ap.add_argument("--list", action="store_true", help="показать файлы категории и выйти")
    args = ap.parse_args()

    print(f"Читаю список файлов репозитория {REPO_ID} ...")
    files = list_repo_files(REPO_ID, repo_type="dataset")

    if args.list:
        for f in files:
            if args.category.lower() in f.lower():
                print(f)
        return

    meta_file = pick_meta(files, args.category)
    reviews_file = pick_reviews(files, args.category)
    print("Скачиваю 2 файла:")
    meta_path = download(meta_file)
    reviews_path = download(reviews_file)

    # Манифест: что именно скачали. Нужен для воспроизводимости (этап 0 и README).
    manifest = {
        "source": f"https://huggingface.co/datasets/{REPO_ID}",
        "category": args.category,
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "meta_file": str(meta_path.relative_to(PROJECT_ROOT)),
        "reviews_file": str(reviews_path.relative_to(PROJECT_ROOT)),
    }
    (RAW_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nМанифест сохранён: data/raw/manifest.json")


if __name__ == "__main__":
    main()