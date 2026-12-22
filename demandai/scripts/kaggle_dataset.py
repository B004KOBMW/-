"""Скачивает датасеты Kaggle и собирает из них выборки для DemandAI.

    python -m scripts.kaggle_dataset                       розничная сеть → sample_data/kaggle
    python -m scripts.kaggle_dataset --online              интернет-магазины → sample_data/appliances, digital, beauty
    python -m scripts.kaggle_dataset --raw raw --out out   указать папки явно

Для --online нужен пакет pyarrow: pip install -r requirements-data.txt"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from app.config import BASE_DIR

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--online", action="store_true", help="бытовая и цифровая техника, косметика (REES46, 1,1 ГБ)")
    ap.add_argument("--raw", type=Path, default=BASE_DIR / "data" / "kaggle_raw", help="папка для исходных файлов")
    ap.add_argument("--out", type=Path, help="папка для выборки (с --online в ней создаются папки направлений)")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.online:
        from app.datasets import online
        online.check_terms()
        result = online.build_all(args.raw, args.out or BASE_DIR / "sample_data")
    else:
        from app.datasets import kaggle
        name = kaggle.check_license()
        kaggle.download(args.raw)
        result = kaggle.build(args.raw, args.out or BASE_DIR / "sample_data" / "kaggle", name)
    print(json.dumps(result, ensure_ascii=False, indent=2))
