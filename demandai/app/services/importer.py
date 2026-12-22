"""Импорт данных из CSV/XLSX и ERP (FR-02), очистка и контроль качества (FR-04)."""
from __future__ import annotations

import gzip
import io
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from ..models import Category, ExternalFactor, ForecastResult, Product, Sale, Store

# Допустимые синонимы колонок (в т.ч. русские названия из выгрузок 1С)
ALIASES = {
    "date": ["date", "sale_date", "дата", "день"],
    "sku": ["sku", "артикул", "item", "product", "товар_код", "код_товара"],
    "store": ["store", "store_code", "магазин", "склад", "код_магазина"],
    "quantity": ["quantity", "qty", "sales", "количество", "продажи", "кол-во"],
    "revenue": ["revenue", "выручка", "сумма"],
    "stock_left": ["stock_left", "stock", "остаток"],
    "is_promo": ["is_promo", "promo", "промо", "акция"],
    "price": ["price", "цена"],
    "name": ["name", "наименование", "название"],
    "category": ["category", "категория"],
    "unit": ["unit", "ед", "единица"],
    "shelf_life": ["shelf_life", "срок_годности"],
    "lead_time_days": ["lead_time_days", "lead_time", "срок_поставки"],
    "pack_size": ["pack_size", "кратность"],
    "code": ["code", "код"],
    "city": ["city", "город"],
    "region": ["region", "регион"],
    "store_type": ["store_type", "type", "тип", "тип_магазина", "формат"],
    "temperature": ["temperature", "temp", "температура"],
    "precipitation": ["precipitation", "осадки"],
    "is_holiday": ["is_holiday", "holiday", "праздник"],
}

_STORE_TYPE_ALIASES = {"продукты": "grocery", "продуктовый": "grocery", "food": "grocery",
                       "техника": "electronics", "электроника": "electronics", "цифровая техника": "electronics",
                       "одежда": "clothing", "одежда и обувь": "clothing", "fashion": "clothing"}

REQUIRED = {
    "sales": ["date", "sku", "store", "quantity"],
    "products": ["sku", "name"],
    "stores": ["code", "name"],
    "external": ["date", "region"],
}


@dataclass
class ImportResult:
    data_type: str
    rows_total: int = 0
    rows_loaded: int = 0
    rows_rejected: int = 0
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__


def read_table(content: bytes, filename: str) -> pd.DataFrame:
    name = filename.lower()
    if name.endswith(".gz"):
        content, name = gzip.decompress(content), name[:-3]
    if name.endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(content))
    else:
        text = content.decode("utf-8-sig", errors="replace")
        sep = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
        df = pd.read_csv(io.StringIO(text), sep=sep)
    return normalize_columns(df)


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    rename = {}
    for col in df.columns:
        key = str(col).strip().lower().replace(" ", "_")
        for canon, names in ALIASES.items():
            if key in names:
                rename[col] = canon
                break
    return df.rename(columns=rename)


def detect_type(df: pd.DataFrame) -> str:
    cols = set(df.columns)
    if {"date", "sku", "store", "quantity"} <= cols:
        return "sales"
    if {"date", "region"} <= cols:
        return "external"
    if {"sku", "name"} <= cols:
        return "products"
    if {"code", "name"} <= cols:
        return "stores"
    raise ValueError("Не удалось определить тип данных по колонкам: " + ", ".join(map(str, df.columns)))


def _to_bool(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.lower().isin({"1", "true", "yes", "да", "y", "t"})


def import_dataframe(db: Session, df: pd.DataFrame, data_type: str | None = None) -> ImportResult:
    data_type = data_type or detect_type(df)
    missing = [c for c in REQUIRED[data_type] if c not in df.columns]
    if missing:
        raise ValueError(f"Нет обязательных колонок для «{data_type}»: {', '.join(missing)}")
    handler = {"sales": _import_sales, "products": _import_products,
               "stores": _import_stores, "external": _import_external}[data_type]
    res = ImportResult(data_type=data_type, rows_total=len(df))
    handler(db, df.copy(), res)
    db.commit()
    return res


def _get_or_create_category(db: Session, name: str, cache: dict) -> int:
    if name not in cache:
        cat = db.scalar(select(Category).where(Category.name == name))
        if not cat:
            cat = Category(name=name)
            db.add(cat)
            db.flush()
        cache[name] = cat.id
    return cache[name]


def _import_products(db: Session, df: pd.DataFrame, res: ImportResult) -> None:
    df = df.dropna(subset=["sku", "name"])
    df["sku"] = df["sku"].astype(str).str.strip()
    df = df.drop_duplicates("sku", keep="last")
    cats: dict = {}
    existing = {p.sku: p for p in db.scalars(select(Product))}
    for r in df.to_dict("records"):
        p = existing.get(r["sku"]) or Product(sku=r["sku"])
        p.name = str(r["name"])
        if pd.notna(r.get("category")):
            p.category_id = _get_or_create_category(db, str(r["category"]), cats)
        p.unit = str(r.get("unit") or "шт") if pd.notna(r.get("unit")) else "шт"
        p.price = max(float(r["price"]), 0.0) if pd.notna(r.get("price")) else (p.price or 0.0)
        p.shelf_life = int(r["shelf_life"]) if pd.notna(r.get("shelf_life")) else None
        p.lead_time_days = int(r["lead_time_days"]) if pd.notna(r.get("lead_time_days")) else (p.lead_time_days or 2)
        p.pack_size = int(r["pack_size"]) if pd.notna(r.get("pack_size")) else (p.pack_size or 1)
        db.add(p)
        res.rows_loaded += 1
    res.rows_rejected = res.rows_total - res.rows_loaded


def _import_stores(db: Session, df: pd.DataFrame, res: ImportResult) -> None:
    df = df.dropna(subset=["code", "name"])
    df["code"] = df["code"].astype(str).str.strip()
    existing = {s.code: s for s in db.scalars(select(Store))}
    for r in df.drop_duplicates("code", keep="last").to_dict("records"):
        s = existing.get(r["code"]) or Store(code=r["code"])
        s.name = str(r["name"])
        s.city = str(r["city"]) if pd.notna(r.get("city")) else None
        s.region = str(r["region"]) if pd.notna(r.get("region")) else s.city
        st = str(r.get("store_type") or "").strip().lower() if pd.notna(r.get("store_type")) else ""
        s.store_type = _STORE_TYPE_ALIASES.get(st, st) or s.store_type or "grocery"
        db.add(s)
        res.rows_loaded += 1
    res.rows_rejected = res.rows_total - res.rows_loaded


def _import_external(db: Session, df: pd.DataFrame, res: ImportResult) -> None:
    df["date"] = pd.to_datetime(df["date"], errors="coerce", dayfirst=False)
    df = df.dropna(subset=["date", "region"])
    df = df.drop_duplicates(["date", "region"], keep="last")
    existing = {(f.factor_date, f.region): f for f in db.scalars(select(ExternalFactor))}
    rows = []
    for r in df.to_dict("records"):
        key = (r["date"].date(), str(r["region"]))
        vals = dict(
            temperature=float(r["temperature"]) if pd.notna(r.get("temperature")) else None,
            precipitation=float(r["precipitation"]) if pd.notna(r.get("precipitation")) else None,
            is_holiday=bool(_to_bool(pd.Series([r.get("is_holiday", 0)])).iloc[0]),
        )
        if key in existing:
            for k, v in vals.items():
                setattr(existing[key], k, v)
        else:
            rows.append(dict(factor_date=key[0], region=key[1], **vals))
    if rows:
        db.execute(insert(ExternalFactor), rows)
    res.rows_loaded = len(df)
    res.rows_rejected = res.rows_total - res.rows_loaded


def _import_sales(db: Session, df: pd.DataFrame, res: ImportResult) -> None:
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["sku"] = df["sku"].astype(str).str.strip()
    df["store"] = df["store"].astype(str).str.strip()
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    bad = df["date"].isna() | df["quantity"].isna() | (df["sku"] == "nan") | (df["store"] == "nan")
    if bad.any():
        res.warnings.append(f"Отклонено строк с пропусками/ошибками формата: {int(bad.sum())}")
    neg = df["quantity"] < 0
    if neg.any():
        res.warnings.append(f"Отклонено строк с отрицательным количеством (возвраты): {int(neg.sum())}")
    df = df[~bad & ~neg]

    for col in ("revenue", "stock_left", "price"):
        df[col] = pd.to_numeric(df[col], errors="coerce") if col in df.columns else np.nan
    df["is_promo"] = _to_bool(df["is_promo"]) if "is_promo" in df.columns else False

    # Дубликаты (одна дата/товар/магазин) – суммируем продажи
    dup = df.duplicated(["date", "sku", "store"], keep=False)
    if dup.any():
        res.warnings.append(f"Найдено и объединено дубликатов: {int(dup.sum())}")
        df = (df.groupby(["date", "sku", "store"], as_index=False)
                .agg(quantity=("quantity", "sum"), revenue=("revenue", "sum"),
                     stock_left=("stock_left", "last"), is_promo=("is_promo", "max"),
                     price=("price", "mean")))

    # Справочники: неизвестные товары и магазины создаются автоматически
    products = {p.sku: p for p in db.scalars(select(Product))}
    for sku in sorted(set(df["sku"]) - set(products)):
        p = Product(sku=sku, name=sku, unit="шт", price=0)
        db.add(p)
        products[sku] = p
        res.warnings.append(f"Создан товар {sku} (нет в справочнике)")
    stores = {s.code: s for s in db.scalars(select(Store))}
    for code in sorted(set(df["store"]) - set(stores)):
        s = Store(code=code, name=code)
        db.add(s)
        stores[code] = s
        res.warnings.append(f"Создан магазин {code} (нет в справочнике)")
    db.flush()

    price_map = {sku: p.price for sku, p in products.items()}
    df["price"] = df["price"].fillna(df["sku"].map(price_map))
    df["revenue"] = df["revenue"].fillna(df["quantity"] * df["price"].fillna(0)).clip(lower=0)
    df["product_id"] = df["sku"].map(lambda s: products[s].id)
    df["store_id"] = df["store"].map(lambda s: stores[s].id)
    df["sale_date"] = df["date"].dt.date

    dmin, dmax = df["sale_date"].min(), df["sale_date"].max()
    existing = {
        (r.product_id, r.store_id, r.sale_date): r.id
        for r in db.execute(select(Sale.id, Sale.product_id, Sale.store_id, Sale.sale_date)
                            .where(Sale.sale_date.between(dmin, dmax)))
    }
    cols = ["product_id", "store_id", "sale_date", "quantity", "revenue", "stock_left", "is_promo", "price"]
    records = df[cols].astype(object).where(df[cols].notna(), None).to_dict("records")
    new_rows, upd_rows = [], []
    for r in records:
        r["is_promo"] = bool(r["is_promo"])
        key = (r["product_id"], r["store_id"], r["sale_date"])
        if key in existing:
            upd_rows.append({"id": existing[key], **r})
        else:
            new_rows.append(r)
    for i in range(0, len(new_rows), 5000):
        db.execute(insert(Sale), new_rows[i:i + 5000])
    if upd_rows:
        db.execute(update(Sale), upd_rows)
    res.rows_loaded = len(records)
    res.rows_rejected = int(bad.sum() + neg.sum())
    if upd_rows:
        res.warnings.append(f"Обновлено ранее загруженных записей: {len(upd_rows)}")
    fill_actuals(db, dmin, dmax)


def fill_actuals(db: Session, dmin, dmax) -> None:
    """Проставляет фактические продажи в ранее сделанные прогнозы (для сравнения план/факт)."""
    sales = {
        (r.product_id, r.store_id, r.sale_date): r.quantity
        for r in db.execute(select(Sale.product_id, Sale.store_id, Sale.sale_date, Sale.quantity)
                            .where(Sale.sale_date.between(dmin, dmax)))
    }
    rows = db.scalars(select(ForecastResult).where(ForecastResult.forecast_date.between(dmin, dmax)))
    for fr in rows:
        q = sales.get((fr.product_id, fr.store_id, fr.forecast_date))
        if q is not None:
            fr.actual_qty = q


# ---------------------------------------------------------------- контроль качества
def load_sales_frame(db: Session) -> pd.DataFrame:
    q = select(Sale.product_id, Sale.store_id, Sale.sale_date, Sale.quantity, Sale.stock_left,
               Sale.is_promo, Sale.price, Sale.revenue)
    df = pd.DataFrame(db.execute(q).all(), columns=["product_id", "store_id", "date", "quantity",
                                                     "stock_left", "is_promo", "price", "revenue"])
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
    return df


def quality_report(db: Session) -> dict:
    df = load_sales_frame(db)
    if df.empty:
        return {"rows": 0, "series": 0, "issues": [], "summary": {}}
    products = {p.id: p for p in db.scalars(select(Product))}
    stores = {s.id: s for s in db.scalars(select(Store))}
    issues = []
    total_gaps = total_outliers = total_zero = 0
    for (pid, sid), g in df.groupby(["product_id", "store_id"]):
        g = g.sort_values("date").set_index("date")
        full = pd.date_range(g.index.min(), g.index.max(), freq="D")
        gaps = len(full) - len(g)
        y = g["quantity"].reindex(full)
        med = y.rolling(28, min_periods=7, center=True).median()
        mad = (y - med).abs().rolling(28, min_periods=7, center=True).median() * 1.4826
        outliers = int(((y - med).abs() > 5 * mad.clip(lower=1)).sum())
        zeros = int((g["quantity"] == 0).sum())
        history_days = len(full)
        total_gaps += gaps
        total_outliers += outliers
        total_zero += zeros
        problems = []
        if gaps:
            problems.append(f"пропущено дней: {gaps}")
        if outliers:
            problems.append(f"выбросов: {outliers}")
        if history_days < 365:
            problems.append(f"история {history_days} дн. (< 12 мес.)")
        if zeros / max(len(g), 1) > 0.3:
            problems.append("редкий спрос (>30% нулевых дней), оценивать по MAE")
        if problems:
            p, s = products[pid], stores[sid]
            issues.append({"sku": p.sku, "product": p.name, "product_id": p.id,
                           "store": s.code, "store_name": s.name, "store_id": s.id, "problems": problems})
    return {
        "rows": int(len(df)),
        "series": int(df.groupby(["product_id", "store_id"]).ngroups),
        "date_from": df["date"].min().date().isoformat(),
        "date_to": df["date"].max().date().isoformat(),
        "summary": {
            "missing_values": int(df["quantity"].isna().sum()),
            "missing_stock": int(df["stock_left"].isna().sum()),
            "gap_days": int(total_gaps),
            "outliers": int(total_outliers),
            "zero_sales_days": int(total_zero),
            "duplicates": 0,  # исключены уникальным ключом (товар, магазин, дата)
        },
        "issues": issues[:200],
    }
