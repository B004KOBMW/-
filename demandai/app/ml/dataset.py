"""Подготовка данных для моделей: временные ряды «товар × магазин» в виде матриц и внешние факторы."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

import holidays as holidays_lib
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import ExternalFactor, Product, Sale, Store
from ..services.settings_store import get_setting


@dataclass
class SeriesData:
    keys: list[tuple[int, int]]          # (product_id, store_id)
    dates: pd.DatetimeIndex              # история, T дней
    Y: np.ndarray                        # (S, T) продажи
    promo: np.ndarray                    # (S, T) 0/1
    price_ratio: np.ndarray              # (S, T) цена / базовая цена
    stock: np.ndarray                    # (S,) остаток на последний день
    censored: np.ndarray                 # (S, T) True – товар закончился (продажи ограничены остатком)
    category: np.ndarray                 # (S,) id категории
    regions: list[str]                   # регион магазина для каждого ряда
    factors: pd.DataFrame                # внешние факторы (date, region, temperature, is_holiday)
    dataset_ref: str
    country: str = ""                    # страна календаря праздников (из настроек набора данных)

    @property
    def n_series(self) -> int:
        return len(self.keys)

    @property
    def last_date(self) -> pd.Timestamp:
        return self.dates[-1]

    def level(self, upto: int | None = None) -> np.ndarray:
        """Средний уровень продаж ряда за последний год – нормировка для глобальных моделей."""
        Yh = self.Y[:, :upto] if upto else self.Y
        lvl = Yh[:, -365:].mean(axis=1)
        return np.where(lvl > 0.1, lvl, 1.0)

    def exog(self, dates: pd.DatetimeIndex) -> dict[str, np.ndarray]:
        """Внешние факторы на произвольные даты (история или будущее), форма (S, len(dates))."""
        S = self.n_series
        uniq_regions = sorted(set(self.regions))
        hol = {r: np.zeros(len(dates)) for r in uniq_regions}
        tmp = {r: np.zeros(len(dates)) for r in uniq_regions}
        years = sorted(set(dates.year))
        try:
            country = holidays_lib.country_holidays(self.country or settings.holiday_country, years=years)
        except (NotImplementedError, KeyError):
            country = {}
        base_hol = np.array([d.date() in country for d in dates], dtype=float)
        f = self.factors
        for r in uniq_regions:
            hol[r] = base_hol.copy()
            fr = f[f["region"] == r] if not f.empty else f
            if not fr.empty:
                fr = fr.set_index("date")
                h = fr["is_holiday"].reindex(dates)
                hol[r] = np.maximum(hol[r], h.fillna(0).astype(float).to_numpy())
                t = fr["temperature"].dropna()
                if not t.empty:
                    # климатическая норма по дню года – используется для будущих дат
                    clim = t.groupby(t.index.day_of_year).mean()
                    clim = clim.reindex(range(1, 367)).interpolate(limit_direction="both")
                    clim = clim.rolling(15, center=True, min_periods=1).mean()
                    known = t.reindex(dates)
                    fill = pd.Series(clim.reindex(dates.day_of_year).to_numpy(), index=dates)
                    tmp[r] = known.fillna(fill).fillna(0).to_numpy()
        reg_idx = [self.regions[i] for i in range(S)]
        return {
            "holiday": np.stack([hol[r] for r in reg_idx]) if S else np.zeros((0, len(dates))),
            "temperature": np.stack([tmp[r] for r in reg_idx]) if S else np.zeros((0, len(dates))),
        }


def calendar(dates: pd.DatetimeIndex) -> dict[str, np.ndarray]:
    doy = dates.day_of_year.to_numpy()
    dow = dates.day_of_week.to_numpy()
    return {
        "dow": dow.astype(float),
        "month": dates.month.to_numpy().astype(float),
        "doy_sin": np.sin(2 * np.pi * doy / 365.25),
        "doy_cos": np.cos(2 * np.pi * doy / 365.25),
        "dow_sin": np.sin(2 * np.pi * dow / 7),
        "dow_cos": np.cos(2 * np.pi * dow / 7),
        "dom": dates.day.to_numpy().astype(float),
        "weekend": (dow >= 5).astype(float),
        "trend": (dates - pd.Timestamp("2020-01-01")).days.to_numpy() / 365.25,
    }


def load_series(db: Session, store_id: int | None = None, product_ids: list[int] | None = None,
                category_id: int | None = None, store_type: str | None = None) -> SeriesData:
    q = select(Sale.product_id, Sale.store_id, Sale.sale_date, Sale.quantity, Sale.is_promo,
               Sale.price, Sale.stock_left)
    if store_id:
        q = q.where(Sale.store_id == store_id)
    if product_ids:
        q = q.where(Sale.product_id.in_(product_ids))
    if category_id:
        q = q.where(Sale.product_id.in_(select(Product.id).where(Product.category_id == category_id)))
    if store_type:
        q = q.where(Sale.store_id.in_(select(Store.id).where(Store.store_type == store_type)))
    df = pd.DataFrame(db.execute(q).all(),
                      columns=["product_id", "store_id", "date", "quantity", "is_promo", "price", "stock"])
    if df.empty:
        raise ValueError("Нет данных о продажах для выбранных условий")
    df["date"] = pd.to_datetime(df["date"])
    dates = pd.date_range(df["date"].min(), df["date"].max(), freq="D")
    keys = sorted({(int(p), int(s)) for p, s in zip(df["product_id"], df["store_id"])})
    kidx = {k: i for i, k in enumerate(keys)}
    S, T = len(keys), len(dates)
    row = np.array([kidx[(p, s)] for p, s in zip(df["product_id"], df["store_id"])])
    col = (df["date"] - dates[0]).dt.days.to_numpy()

    Y = np.zeros((S, T))
    Y[row, col] = df["quantity"].astype(float).to_numpy()
    promo = np.zeros((S, T))
    promo[row, col] = df["is_promo"].astype(float).to_numpy()
    price = np.full((S, T), np.nan)
    price[row, col] = pd.to_numeric(df["price"], errors="coerce").to_numpy()
    price = pd.DataFrame(price).ffill(axis=1).bfill(axis=1).to_numpy()
    base_price = np.nanmedian(np.where(np.isnan(price), np.nan, price), axis=1)
    base_price = np.where(np.isfinite(base_price) & (base_price > 0), base_price, 1.0)
    price_ratio = np.nan_to_num(price / base_price[:, None], nan=1.0)

    stock_mat = np.full((S, T), np.nan)
    stock_mat[row, col] = pd.to_numeric(df["stock"], errors="coerce").to_numpy()
    censored = stock_mat <= 0  # NaN -> False
    ds = get_setting(db, "dataset")
    if ds["gaps_unknown"]:  # в этом наборе нет записи – значит, данных нет, а не «продано 0»
        observed = np.zeros((S, T), bool)
        observed[row, col] = True
        censored |= ~observed

    stock_df = df.dropna(subset=["stock"]).sort_values("date").groupby(["product_id", "store_id"])["stock"].last()
    stock = np.array([float(stock_df.get(k, 0.0)) for k in keys])

    prods = {p.id: p for p in db.scalars(select(Product))}
    stores = {s.id: s for s in db.scalars(select(Store))}
    category = np.array([prods[p].category_id or 0 for p, _ in keys])
    regions = [(stores[s].region or stores[s].city or "default") for _, s in keys]

    fq = select(ExternalFactor.factor_date, ExternalFactor.region, ExternalFactor.temperature,
                ExternalFactor.is_holiday)
    factors = pd.DataFrame(db.execute(fq).all(), columns=["date", "region", "temperature", "is_holiday"])
    if not factors.empty:
        factors["date"] = pd.to_datetime(factors["date"])
        factors["is_holiday"] = factors["is_holiday"].astype(float)
        factors["temperature"] = pd.to_numeric(factors["temperature"], errors="coerce")

    ref_src = f"{len(df)}|{dates[0].date()}|{dates[-1].date()}|{df['quantity'].sum():.3f}"
    ref = f"sales[{dates[0].date()}..{dates[-1].date()}] rows={len(df)} sha={hashlib.sha256(ref_src.encode()).hexdigest()[:12]}"
    return SeriesData(keys, dates, Y, promo, price_ratio, stock, censored, category, regions, factors, ref,
                      ds["country"])
