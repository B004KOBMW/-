"""Скачивает датасет Kaggle и собирает из него выборку для DemandAI.

    python -m scripts.kaggle_dataset                       обновить sample_data/kaggle
    python -m scripts.kaggle_dataset --raw raw --out out   указать папки явно"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from app.config import BASE_DIR
from app.datasets.kaggle import build, check_license, download

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=Path, default=BASE_DIR / "data" / "kaggle_raw", help="папка для исходных файлов")
    ap.add_argument("--out", type=Path, default=BASE_DIR / "sample_data" / "kaggle", help="папка для выборки")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    name = check_license()
    download(args.raw)
    print(json.dumps(build(args.raw, args.out, name), ensure_ascii=False, indent=2))
