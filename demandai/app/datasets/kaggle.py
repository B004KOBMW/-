"""Датасет Kaggle «Retail Sales Data»: проверка лицензии, скачивание, отбор рядов и приведение к формату DemandAI.

Источник: https://www.kaggle.com/datasets/berkayalan/retail-sales-data – реальные дневные продажи турецкой
розничной сети за 2017–2019 гг. (19,5 млн строк, 144 магазина, 649 товаров), лицензия CC0 (общественное достояние).

Полный файл продаж занимает 1 ГБ, поэтому готовая выборка лежит в sample_data/kaggle, а пересобирает её
команда `python -m scripts.kaggle_dataset` (в GitHub Actions это делает workflow «DemandAI · данные и модели»)."""
from __future__ import annotations

import gzip
import json
import logging
import os
import re
import zipfile
from pathlib import Path

import httpx
import pandas as pd

from . import kaggle_names as names

log = logging.getLogger("demandai")

DATASET = "berkayalan/retail-sales-data"
DATASET_URL = f"https://www.kaggle.com/datasets/{DATASET}"
DOWNLOAD_URL = f"https://www.kaggle.com/api/v1/datasets/download/{DATASET}"
EXPECTED_LICENSE = "CC0"
RAW_FILES = ("sales.csv", "product_hierarchy.csv", "store_cities.csv")

TEST_DAYS = 28       # отложенный период: при отборе рядов не используется, иначе оценка была бы завышена
STATS_DAYS = 730     # по скольким дням до отложенного периода считается статистика ряда
STORES = {"ST01": 4, "ST02": 2, "ST03": 2, "ST04": 4}  # сколько магазинов каждого формата взять
MIN_MEAN = 2.0       # средние продажи ряда, ед. в день
MIN_COVERAGE = 0.95  # доля дней, за которые есть запись
# Суммы в источнике – в турецких лирах, приложение работает в тенге. Курс один на все годы (средний за 2019 год,
# последний год данных), чтобы колебания валюты не выглядели как изменения цен.
TRY_KZT = 67.5


def tenge_meta() -> dict:
    return {"currency": "₸", "currency_note": f"лиры пересчитаны в тенге по среднему курсу 2019 года, {TRY_KZT}".replace(".", ",")}


def to_tenge(lira: pd.Series) -> pd.Series:
    """Лиры, округлённые до курушей → целые тенге."""
    return (lira.astype("float64").round(2) * TRY_KZT).round()


def _auth() -> dict:
    if os.getenv("KAGGLE_API_TOKEN"):
        return {"headers": {"Authorization": f"Bearer {os.environ['KAGGLE_API_TOKEN']}"}}
    if os.getenv("KAGGLE_USERNAME") and os.getenv("KAGGLE_KEY"):
        return {"auth": (os.environ["KAGGLE_USERNAME"], os.environ["KAGGLE_KEY"])}
    return {}


def check_license() -> str | None:
    """Лицензия с карточки датасета. Если она изменилась – ошибка; если карточка недоступна – None."""
    try:
        r = httpx.get(DATASET_URL, timeout=60, follow_redirects=True)
        r.raise_for_status()
        m = re.search(r'"license":\s*\{[^{}]*?"name":\s*"([^"]+)"', r.text)
    except httpx.HTTPError as exc:
        log.warning("Карточка датасета недоступна: %s", exc)
        return None
    if not m:
        log.warning("Лицензия на карточке датасета не найдена")
        return None
    if not m.group(1).startswith(EXPECTED_LICENSE):
        raise ValueError(f"Лицензия датасета изменилась: {m.group(1)} (ожидалась {EXPECTED_LICENSE})")
    return m.group(1)


def download(raw_dir: Path) -> None:
    """Скачивает архив и распаковывает только нужные файлы."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    if all((raw_dir / f).exists() for f in RAW_FILES):
        return
    archive = raw_dir / "archive.zip.part"
    log.info("Скачивание датасета %s ...", DATASET_URL)
    with httpx.stream("GET", DOWNLOAD_URL, timeout=120, follow_redirects=True, **_auth()) as r:
        r.raise_for_status()
        with open(archive, "wb") as fh:
            for chunk in r.iter_bytes(1 << 20):
                fh.write(chunk)
    with zipfile.ZipFile(archive) as z:
        names = {Path(n).name: n for n in z.namelist()}
        missing = [f for f in RAW_FILES if f not in names]
        if missing:
            raise ValueError(f"В архиве Kaggle нет файлов: {', '.join(missing)}")
        for f in RAW_FILES:
            tmp = raw_dir / (f + ".part")
            with z.open(names[f]) as src, open(tmp, "wb") as dst:
                while chunk := src.read(1 << 20):
                    dst.write(chunk)
            tmp.replace(raw_dir / f)
    archive.unlink()


def _read_sales(path: Path) -> pd.DataFrame:
    dtypes = {"product_id": "category", "store_id": "category", "sales": "float32", "revenue": "float32",
              "stock": "float32", "price": "float32", "promo_bin_1": "category", "promo_bin_2": "category"}
    df = pd.read_csv(path, usecols=[*dtypes, "date"], dtype=dtypes, parse_dates=["date"])
    # строки без продаж – дни, за которые сеть не передала данные (в т. ч. весь ноябрь и декабрь 2019)
    return df[df["sales"].notna()]


def select_series(sales: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    """Отбирает ряды «товар × магазин» с заметным спросом и почти полной историей.

    Последние TEST_DAYS дней не участвуют: на них потом измеряется точность моделей."""
    cut = sales["date"].max() - pd.Timedelta(days=TEST_DAYS)
    hist = sales[(sales["date"] <= cut) & (sales["date"] > cut - pd.Timedelta(days=STATS_DAYS))]
    g = (hist.groupby(["product_id", "store_id"], observed=True)["sales"].agg(["size", "mean"]).reset_index()
         .merge(stores, on="store_id"))
    g = g[(g["size"] >= MIN_COVERAGE * STATS_DAYS) & (g["mean"] >= MIN_MEAN)]
    volume = g.groupby(["storetype_id", "store_id"])["mean"].sum().reset_index()
    chosen: list[str] = []
    for fmt, n in STORES.items():
        top = volume[volume["storetype_id"] == fmt].sort_values(["mean", "store_id"], ascending=[False, True])
        chosen += top["store_id"].head(n).tolist()
    return g[g["store_id"].isin(chosen)][["product_id", "store_id"]].astype(str)


def build(raw_dir: Path, out_dir: Path, license_name: str | None = None) -> dict:
    """Собирает файлы stores.csv, products.csv, sales.csv.gz и dataset.json."""
    sales = _read_sales(raw_dir / "sales.csv")
    stores = pd.read_csv(raw_dir / "store_cities.csv", dtype=str)
    products = pd.read_csv(raw_dir / "product_hierarchy.csv", dtype=str)
    total = len(sales)
    keys = select_series(sales, stores)
    if keys.empty:
        raise ValueError("Ни один ряд не прошёл отбор – проверьте формат датасета")
    sales = sales.astype({"product_id": str, "store_id": str}).merge(keys, on=["product_id", "store_id"])
    sales = sales.sort_values(["store_id", "product_id", "date"])
    sales["is_promo"] = (sales["promo_bin_1"].notna() | sales["promo_bin_2"].notna()).astype(int)
    out_dir.mkdir(parents=True, exist_ok=True)

    out = pd.DataFrame({"date": sales["date"].dt.strftime("%Y-%m-%d"), "sku": sales["product_id"],
                        "store": sales["store_id"], "quantity": sales["sales"].round(3),
                        "revenue": to_tenge(sales["revenue"]), "stock_left": sales["stock"].round(3),
                        "is_promo": sales["is_promo"], "price": to_tenge(sales["price"])})
    # mtime=0: одинаковые данные дают одинаковый файл
    (out_dir / "sales.csv.gz").write_bytes(
        gzip.compress(out.to_csv(index=False, lineterminator="\n").encode(), mtime=0))

    st = stores[stores["store_id"].isin(keys["store_id"])].sort_values("store_id")
    city = "Город " + st["city_id"].str[1:].astype(int).astype(str)
    pd.DataFrame({"code": st["store_id"], "name": st["store_id"].map(names.store_name),
                  "city": city, "region": city, "store_type": st["storetype_id"]}
                 ).to_csv(out_dir / "stores.csv", index=False, lineterminator="\n")

    price = sales.dropna(subset=["price"]).sort_values("date").groupby("product_id")["price"].last()
    price = to_tenge(price)
    pr = products[products["product_id"].isin(keys["product_id"])].sort_values("product_id")
    pd.DataFrame({"sku": pr["product_id"], "name": pr["product_id"].map(names.product_name),
                  "category": pr["hierarchy2_id"].map(names.category_name), "unit": "шт",
                  "price": pr["product_id"].map(price)}
                 ).to_csv(out_dir / "products.csv", index=False, lineterminator="\n")

    meta = {"code": "kaggle", "name": "Retail Sales Data (Kaggle)", "url": DATASET_URL,
            "license": license_name or "CC0: Public Domain", **tenge_meta(), "country": "TR",
            "synthetic": False, "gaps_unknown": True,
            "note": names.NOTE,
            "source_rows": total, "rows": len(out), "series": len(keys),
            "date_from": out["date"].min(), "date_to": out["date"].max()}
    (out_dir / "dataset.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def prepare(out_dir: Path) -> dict:
    """Описание готовой выборки; если её нет – скачивает датасет и собирает её."""
    if not (out_dir / "dataset.json").exists():
        raw = out_dir / "raw"
        name = check_license()
        download(raw)
        build(raw, out_dir, name)
    return json.loads((out_dir / "dataset.json").read_text(encoding="utf-8"))
