"""Наборы интернет-магазинов: бытовая техника, цифровая техника, косметика (реальные покупки, источник REES46).

* Техника – «eCommerce behavior data from multi category store» (октябрь 2019 – апрель 2020, 6,1 млн покупок).
  Берётся его готовая выжимка в одном архиве на 660 МБ (подготовка RAPIDS для RecSys 2020): исходные файлы
  за декабрь–апрель на Kaggle не выложены. Покупки в ней те же, повторная покупка товара в одной сессии считается одной.
* Косметика – «eCommerce Events History in Cosmetics Shop» (октябрь 2019 – февраль 2020, 1,3 млн покупок).

В файлах цены в долларах, но пересчитаны из местной валюты по одному курсу. Для техники курс восстановлен точно:
при умножении на 388,5 цены становятся круглыми тенговыми (93 080, 338 700, 62 890 ₸). У косметики так же
восстанавливаются рубли (× 63), а рубли переводятся в тенге по среднему курсу за период данных.

Готовые выборки лежат в sample_data/<направление>, пересобирает их
`python -m scripts.kaggle_dataset --online`."""
from __future__ import annotations

import gzip
import json
import logging
import re
import zipfile
from pathlib import Path

import httpx
import pandas as pd

from .kaggle import _auth

log = logging.getLogger("demandai")

TEST_DAYS = 28       # отложенный период: при отборе товаров не используется
MIN_COVERAGE = 0.9   # доля дней с продажами
SHOP_URL = "https://www.kaggle.com/datasets/mkechinov/ecommerce-behavior-data-from-multi-category-store"
SHOP_FILE = "dschettler8845/recsys-2020-ecommerce-dataset"
BEAUTY_FILE = "mkechinov/ecommerce-events-history-in-cosmetics-shop"
BEAUTY_URL = f"https://www.kaggle.com/datasets/{BEAUTY_FILE}"
LICENSE = "бесплатно с указанием источника (REES46, rees46.com)"

USD_KZT = 388.5      # курс, по которому цены техники переведены в доллары: возвращает исходные цены в тенге
USD_RUB = 63.0       # то же для косметики: возвращает исходные цены в рублях
RUB_KZT = 6.05       # средний курс за октябрь 2019 – февраль 2020

# категория в файле → (категория в приложении, название товара в единственном числе, сколько товаров взять)
APPLIANCES = {
    "electronics.video.tv": ("Телевизоры", "Телевизор", 8),
    "appliances.kitchen.washer": ("Стиральные машины", "Стиральная машина", 7),
    "appliances.environment.vacuum": ("Пылесосы", "Пылесос", 7),
    "appliances.kitchen.refrigerators": ("Холодильники", "Холодильник", 4),
    "appliances.kitchen.microwave": ("Микроволновые печи", "Микроволновка", 4),
    "appliances.kitchen.blender": ("Мелкая кухонная техника", "Блендер", 3),
    "appliances.kitchen.kettle": ("Мелкая кухонная техника", "Чайник", 2),
    "appliances.kitchen.meat_grinder": ("Мелкая кухонная техника", "Мясорубка", 1),
    "appliances.environment.water_heater": ("Водонагреватели", "Водонагреватель", 3),
    "appliances.sewing_machine": ("Швейные машины", "Швейная машина", 1),
}
DIGITAL = {
    "electronics.smartphone": ("Смартфоны", "Смартфон", 16),
    "electronics.audio.headphone": ("Наушники", "Наушники", 7),
    "electronics.clocks": ("Умные часы", "Умные часы", 7),
    "electronics.tablet": ("Планшеты", "Планшет", 4),
    "computers.notebook": ("Компьютеры и печать", "Ноутбук", 2),
    "computers.peripherals.printer": ("Компьютеры и печать", "Принтер", 1),
    "electronics.telephone": ("Кнопочные телефоны", "Телефон", 2),
}
# У косметики категория в файле почти всегда пустая, поэтому она задана по специализации бренда
BEAUTY_BRANDS = {
    "grattol": ("Гель-лаки", "Гель-лак"), "uno": ("Гель-лаки", "Гель-лак"), "bluesky": ("Гель-лаки", "Гель-лак"),
    "cnd": ("Гель-лаки", "Гель-лак"), "haruyama": ("Гель-лаки", "Гель-лак"),
    "runail": ("Маникюр", "Материал для маникюра"), "irisk": ("Маникюр", "Материал для маникюра"),
    "masura": ("Маникюр", "Материал для маникюра"), "severina": ("Маникюр", "Материал для маникюра"),
    "ingarden": ("Маникюр", "Материал для маникюра"), "domix": ("Маникюр", "Материал для маникюра"),
    "jessnail": ("Маникюр", "Материал для маникюра"), "zinger": ("Инструменты", "Инструмент"),
    "staleks": ("Инструменты", "Инструмент"),
    "freedecor": ("Дизайн ногтей", "Дизайн ногтей"), "bpw.style": ("Дизайн ногтей", "Дизайн ногтей"),
    "milv": ("Дизайн ногтей", "Дизайн ногтей"), "pole": ("Дизайн ногтей", "Дизайн ногтей"),
    "italwax": ("Депиляция", "Воск"), "depilflax": ("Депиляция", "Воск"),
    "estel": ("Волосы", "Средство для волос"), "kapous": ("Волосы", "Средство для волос"), "concept": ("Волосы", "Средство для волос"),
    "lovely": ("Ресницы и брови", "Материал для ресниц"), "nagaraku": ("Ресницы и брови", "Материал для ресниц"),
    "browxenna": ("Ресницы и брови", "Хна для бровей"), "art-visage": ("Макияж", "Косметика"),
}
BRANDS = {"lg": "LG", "jbl": "JBL", "arg": "ARG", "tcl": "TCL", "hp": "HP", "uno": "UNO", "cnd": "CND",
          "bpw.style": "BPW.Style", "tp-link": "TP-Link", "ingarden": "InGarden", "italwax": "ItalWax",
          "art-visage": "Art-Visage", "oppo": "OPPO", "browxenna": "BrowXenna"}

NOTE_TECH = ("реальные покупки в интернет-магазине; коды, бренды и категории настоящие, "
             "название составлено из категории, бренда и цены")
NOTE_BEAUTY = ("реальные покупки в интернет-магазине; коды и бренды настоящие, категория указана по специализации "
               "бренда")

SECTORS = {
    "appliances": {"store": ("ONLINE-T1", "Онлайн-магазин техники"), "url": SHOP_URL, "note": NOTE_TECH,
                   "name": "eCommerce behavior data from multi category store (REES46)", "country": "KZ",
                   "currency_note": "цены в тенге, как в самом магазине"},
    "digital": {"store": ("ONLINE-T2", "Онлайн-магазин электроники"), "url": SHOP_URL, "note": NOTE_TECH,
                "name": "eCommerce behavior data from multi category store (REES46)", "country": "KZ",
                "currency_note": "цены в тенге, как в самом магазине"},
    "beauty": {"store": ("ONLINE-K1", "Онлайн-магазин косметики"), "url": BEAUTY_URL, "note": NOTE_BEAUTY,
               "name": "eCommerce Events History in Cosmetics Shop (REES46)", "country": "RU",
               "currency_note": f"рубли переведены в тенге по среднему курсу {RUB_KZT:.2f}".replace(".", ",")},
}


def _download(ref: str, path: Path) -> Path:
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    log.info("Скачивание %s ...", ref)
    tmp = path.with_suffix(".part")
    with httpx.stream("GET", f"https://www.kaggle.com/api/v1/datasets/download/{ref}", timeout=120,
                      follow_redirects=True, **_auth()) as r:
        r.raise_for_status()
        with open(tmp, "wb") as fh:
            for chunk in r.iter_bytes(1 << 20):
                fh.write(chunk)
    tmp.replace(path)
    return path


def check_terms() -> None:
    """Проверяет, что на карточках по-прежнему указан источник REES46, на который мы ссылаемся."""
    for url in (SHOP_URL, BEAUTY_URL):
        try:
            r = httpx.get(url, timeout=60, follow_redirects=True)
            r.raise_for_status()
        except httpx.HTTPError as exc:
            log.warning("Карточка датасета недоступна: %s", exc)
            continue
        if not re.search("rees46", r.text, re.I):
            raise ValueError(f"На карточке {url} больше не указан источник REES46 – проверьте условия использования")


def _shop_purchases(archive: Path) -> pd.DataFrame:
    """Покупки в магазине техники: день (по времени Алматы), товар, бренд, категория, цена в тенге."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq  # нужен только для пересборки (requirements-data.txt)
    cols = ["event_time", "event_type", "product_id", "brand", "price", "cat_0", "cat_1", "cat_2"]
    parts = []
    with zipfile.ZipFile(archive) as z:
        for name in ("train.parquet", "val.parquet", "test.parquet"):
            with z.open(name) as fh:
                for b in pq.ParquetFile(fh).iter_batches(1_000_000, columns=cols):
                    t = b.filter(pc.equal(b["event_type"], "purchase")).to_pandas()
                    parts.append(pd.DataFrame({
                        "day": _local_day(t["event_time"], 6), "month": t["event_time"].str[:7].astype("category"),
                        "sku": t["product_id"].astype("int64"), "brand": t["brand"].astype(str),
                        "price": t["price"].astype(float),
                        "cat": t["cat_0"].astype(str) + "." + t["cat_1"].astype(str) + "." + t["cat_2"].astype(str)}))
    d = pd.concat(parts, ignore_index=True)
    # с декабря 2019 коды категорий в источнике перепутаны (смартфоны записаны в «construction.tools»),
    # поэтому категория берётся по октябрю и ноябрю
    good = d[d["month"].isin(["2019-10", "2019-11"]) & (d["cat"] != "NA.NA.NA")]
    cat = (good.groupby(["sku", "cat"]).size().reset_index(name="n").sort_values(["sku", "n"], kind="stable")
           .drop_duplicates("sku", keep="last").set_index("sku")["cat"].str.replace(".NA", "", regex=False))
    d["cat"] = d["sku"].map(cat)
    d["price"] = (d["price"] * USD_KZT / 10).round() * 10
    return d.drop(columns="month")


def _beauty_purchases(archive: Path) -> pd.DataFrame:
    """Покупки в магазине косметики: день (по московскому времени), товар, бренд, цена в тенге."""
    parts = []
    with zipfile.ZipFile(archive) as z:
        for name in sorted(n for n in z.namelist() if n.endswith(".csv")):
            with z.open(name) as fh:
                for t in pd.read_csv(fh, usecols=["event_time", "event_type", "product_id", "brand", "price"],
                                     dtype={"event_type": "category", "brand": str}, chunksize=1_000_000):
                    t = t[t["event_type"] == "purchase"]
                    parts.append(pd.DataFrame({"day": _local_day(t["event_time"], 3),
                                               "sku": t["product_id"].astype("int64"),
                                               "brand": t["brand"], "price": t["price"].astype(float)}))
    d = pd.concat(parts, ignore_index=True)
    d = d[d["price"] > 0]
    d["cat"] = d["brand"].where(d["brand"].isin(list(BEAUTY_BRANDS)))
    d["price"] = ((d["price"] * USD_RUB).round() * RUB_KZT / 5).round() * 5
    return d


def _local_day(event_time: pd.Series, utc_offset: int) -> pd.Series:
    t = pd.to_datetime(event_time.str[:13], format="%Y-%m-%d %H")
    return (t + pd.Timedelta(hours=utc_offset)).dt.normalize()


def _valid_days(d: pd.DataFrame) -> pd.DatetimeIndex:
    """Дни с полными данными: в источнике есть пропуски (например, 15 ноября и 20–21 апреля).

    День считается неполным, если покупок меньше 60 % от медианы двух недель вокруг него."""
    total = d.groupby("day").size()
    total = total.reindex(pd.date_range(total.index.min(), total.index.max()), fill_value=0)
    ok = total >= 0.6 * total.rolling(15, center=True, min_periods=5).median()
    return total.index[ok]


def _price_label(v: float) -> str:
    if v >= 10000:
        return f"{v / 1000:.0f} тыс. ₸"
    return f"{round(v, -1):,.0f}".replace(",", " ") + " ₸"


def _brand(b) -> str:
    b = str(b)
    if b in ("NA", "nan", "None", ""):
        return ""
    return BRANDS.get(b, b[:1].upper() + b[1:])


def _pick(d: pd.DataFrame, sector: str, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Отбор товаров: заметный спрос и продажи почти каждый день. Последние TEST_DAYS дней не участвуют."""
    hist_days = days[days <= days.max() - pd.Timedelta(days=TEST_DAYS)]
    h = d[d["day"].isin(hist_days)]
    g = h.groupby("sku").agg(cat=("cat", "first"), brand=("brand", "first"), n=("price", "size"),
                             days=("day", "nunique"), price=("price", "median")).reset_index()
    g["mean"] = g["n"] / len(hist_days)
    cover = 0.95 if sector == "beauty" else MIN_COVERAGE
    g = g[(g["days"] >= cover * len(hist_days)) & (g["mean"] >= 5) & g["cat"].notna()]
    g = g.sort_values(["n", "sku"], ascending=[False, True])
    if sector == "beauty":
        g = g.groupby("cat").head(6).head(40)
        g["category"] = g["cat"].map(lambda c: BEAUTY_BRANDS[c][0])
        g["kind"] = g["cat"].map(lambda c: BEAUTY_BRANDS[c][1])
    else:
        table = APPLIANCES if sector == "appliances" else DIGITAL
        g = g[g["cat"].isin(list(table))]
        g = pd.concat([x.head(table[c][2]) for c, x in g.groupby("cat")])
        g["category"] = g["cat"].map(lambda c: table[c][0])
        g["kind"] = g["cat"].map(lambda c: table[c][1])
    base = (g["kind"] + " " + g["brand"].map(_brand)).str.strip() + ", " + g["price"].map(_price_label)
    order = base.groupby(base).cumcount() + 1
    g["name"] = base.where(base.groupby(base).transform("size") == 1, base + " №" + order.astype(str))
    return g.sort_values("sku").reset_index(drop=True)


def _daily(d: pd.DataFrame, items: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Дневные продажи по товарам. Нет строки – данных за день нет.

    Если товар, который покупают каждый день, не продавался три дня подряд и дольше, считаем, что его не было
    в наличии: спрос в эти дни неизвестен. Одиночные дни без покупок остаются нулевыми продажами."""
    out = []
    d = d[d["sku"].isin(items["sku"]) & d["day"].isin(days)]
    for sku, x in d.groupby("sku"):
        g = x.groupby("day")["price"].agg(["size", "sum", "median"])
        g = g.reindex(days[days >= g.index.min()])
        price = g["median"].ffill()
        qty = g["size"].fillna(0)
        run = (qty > 0).cumsum()
        missing = (qty == 0) & (qty.groupby(run).transform(lambda s: (s == 0).sum()) >= 3)
        # скидка: цена хотя бы на 5 % ниже обычной за последние четыре недели
        usual = price.rolling(28, min_periods=7).median()
        promo = (price <= 0.95 * usual).astype(int)
        t = pd.DataFrame({"date": g.index.strftime("%Y-%m-%d"), "sku": sku, "quantity": qty.to_numpy().astype(int),
                          "revenue": g["sum"].fillna(0).to_numpy(), "stock_left": "", "is_promo": promo.to_numpy(),
                          "price": price.to_numpy()})
        out.append(t[~missing.to_numpy()])
    return pd.concat(out, ignore_index=True)


def build(purchases: pd.DataFrame, sector: str, out_dir: Path) -> dict:
    """Собирает stores.csv, products.csv, sales.csv.gz и dataset.json одного направления."""
    cfg = SECTORS[sector]
    days = _valid_days(purchases)
    items = _pick(purchases, sector, days)
    if items.empty:
        raise ValueError(f"{sector}: ни один товар не прошёл отбор – проверьте формат датасета")
    sales = _daily(purchases, items, days)
    code, title = cfg["store"]
    sales.insert(2, "store", code)
    for c in ("revenue", "price"):
        sales[c] = sales[c].round().astype("int64")
    sales = sales.sort_values(["sku", "date"])
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "sales.csv.gz").write_bytes(
        gzip.compress(sales.to_csv(index=False, lineterminator="\n").encode(), mtime=0))
    pd.DataFrame({"code": [code], "name": [title], "city": ["Онлайн"], "region": [f"Онлайн ({cfg['country']})"],
                  "store_type": ["online"]}).to_csv(out_dir / "stores.csv", index=False, lineterminator="\n")
    last = sales.groupby("sku")["price"].last()
    pd.DataFrame({"sku": items["sku"], "name": items["name"], "category": items["category"], "unit": "шт",
                  "price": items["sku"].map(last)}
                 ).to_csv(out_dir / "products.csv", index=False, lineterminator="\n")
    meta = {"code": f"kaggle-{sector}", "name": cfg["name"], "url": cfg["url"], "license": LICENSE,
            "currency": "₸", "currency_note": cfg["currency_note"], "country": cfg["country"], "synthetic": False,
            "gaps_unknown": True, "promo_known": False, "note": cfg["note"],
            "source_rows": len(purchases), "rows": len(sales), "series": len(items), "date_from": sales["date"].min(), "date_to": sales["date"].max()}
    (out_dir / "dataset.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta


def build_all(raw_dir: Path, out_root: Path) -> dict[str, dict]:
    """Скачивает источники (если их ещё нет) и собирает все направления интернет-магазинов."""
    shop = _shop_purchases(_download(SHOP_FILE, raw_dir / "shop.zip"))
    metas = {s: build(shop, s, out_root / s) for s in ("appliances", "digital")}
    del shop
    beauty = _beauty_purchases(_download(BEAUTY_FILE, raw_dir / "beauty.zip"))
    metas["beauty"] = build(beauty, "beauty", out_root / "beauty")
    return metas
