"""Аналитика поверх продаж и последнего прогноза: обзор сети, «Требует внимания», сценарии «Что если»,
ABC/XYZ-анализ ассортимента и карточка товара."""
from __future__ import annotations

import math
from datetime import timedelta

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..ml.base import RHO_SERIES, spread
from ..ml.registry import model_details
from ..models import (Category, ForecastRequest, ForecastResult, MLModel, Product, Sale, Store,
                      store_type_name)
from ..sectors import current_sector
from .reports import Periods, _sales_df, has_stock, last_sales_date
from .settings_store import get_setting

SOON_DAYS = 7          # «скоро закончится»: запаса меньше, чем на срок поставки + столько дней
EXCESS_DAYS = 60       # «излишек»: запаса больше, чем на столько дней прогнозных продаж
KEEP_DAYS = 30         # сколько дней запаса считается нормой при расчёте лишнего


# ------------------------------------------------------------------ общие выборки
def network_forecast(db: Session) -> ForecastRequest | None:
    """Последний готовый прогноз по всей сети (без фильтров) – основа обзора и сценариев."""
    for r in db.scalars(select(ForecastRequest).where(ForecastRequest.status == "done")
                        .order_by(ForecastRequest.id.desc()).limit(200)):
        if not (r.store_id or r.store_type or r.category_id or r.product_ids):
            return r
    return None


def _scope(q, product_id=None, store_id=None, category_id=None, store_type=None, *, col_p, col_s):
    if product_id:
        q = q.where(col_p == product_id)
    if store_id:
        q = q.where(col_s == store_id)
    if category_id:
        q = q.where(col_p.in_(select(Product.id).where(Product.category_id == category_id)))
    if store_type:
        q = q.where(col_s.in_(select(Store.id).where(Store.store_type == store_type)))
    return q


def forecast_frame(db: Session, req: ForecastRequest | None, **scope) -> pd.DataFrame:
    cols = ["product_id", "store_id", "date", "pred", "l80", "u80", "l95", "u95"]
    if req is None:
        return pd.DataFrame(columns=cols)
    R = ForecastResult
    q = select(R.product_id, R.store_id, R.forecast_date, R.predicted_qty, R.lower_80, R.upper_80, R.lower_95,
               R.upper_95).where(R.request_id == req.id).order_by(R.forecast_date)
    df = pd.DataFrame(db.execute(_scope(q, col_p=R.product_id, col_s=R.store_id, **scope)).all(), columns=cols)
    df["date"] = pd.to_datetime(df["date"])
    return df


def _daily_forecast(fc: pd.DataFrame, weight: pd.Series | None = None) -> dict:
    """Сумма прогноза по рядам за каждый день. Границы складываются с учётом частично связанных ошибок."""
    if fc.empty:
        return {"dates": [], "pred": [], "lower": [], "upper": []}
    w = 1.0 if weight is None else weight
    up, lo = (fc["u80"] - fc["pred"]) * w, (fc["pred"] - fc["l80"]) * w
    d = pd.DataFrame({"date": fc["date"], "p": fc["pred"] * w, "up": up, "up2": up ** 2, "lo": lo,
                      "lo2": lo ** 2}).groupby("date").sum().sort_index()
    return {"dates": [x.date().isoformat() for x in d.index], "pred": d["p"].round(2).tolist(),
            "lower": np.clip(d["p"] - spread(d["lo2"], d["lo"], RHO_SERIES), 0, None).round(2).tolist(),
            "upper": (d["p"] + spread(d["up2"], d["up"], RHO_SERIES)).round(2).tolist()}


def series_state(db: Session, **scope) -> pd.DataFrame:
    """Последние известные цена и остаток каждого ряда «товар × магазин» и его атрибуты."""
    end = last_sales_date(db)
    cols = ["product_id", "store_id", "stock", "price"]
    if not end:
        return pd.DataFrame(columns=cols)
    S = Sale
    q = select(S.product_id, S.store_id, S.sale_date, S.stock_left, S.price, S.revenue, S.quantity).where(
        S.sale_date > end - timedelta(days=90)).order_by(S.sale_date)
    df = pd.DataFrame(db.execute(_scope(q, col_p=S.product_id, col_s=S.store_id, **scope)).all(),
                      columns=["product_id", "store_id", "date", "stock", "price", "revenue", "quantity"])
    if df.empty:
        return pd.DataFrame(columns=cols)
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    paid = df["revenue"] / df["quantity"].where(df["quantity"] > 0)
    df["price"] = df["price"].fillna(paid)
    g = df.groupby(["product_id", "store_id"])
    out = g[["stock", "price"]].last().reset_index()          # last() берёт последнее непустое значение
    prods = {p.id: p for p in db.scalars(select(Product))}
    stores = {s.id: s for s in db.scalars(select(Store))}
    lead = int(get_setting(db, "replenishment")["default_lead_time"])
    out["price"] = out["price"].fillna(out["product_id"].map(lambda i: prods[i].price)).astype(float)
    out["sku"] = out["product_id"].map(lambda i: prods[i].sku)
    out["product"] = out["product_id"].map(lambda i: prods[i].name)
    out["category_id"] = out["product_id"].map(lambda i: prods[i].category_id or 0)
    out["store"] = out["store_id"].map(lambda i: stores[i].name)
    out["lead"] = out["product_id"].map(lambda i: prods[i].lead_time_days or lead).astype(int)
    return out


# ------------------------------------------------------------------ «Требует внимания»
def stock_cover(db: Session, req: ForecastRequest | None = None, **scope) -> pd.DataFrame:
    """На сколько дней хватит текущего остатка каждого ряда, если продажи пойдут по прогнозу."""
    st = series_state(db, **scope)
    fc = forecast_frame(db, req or network_forecast(db), **scope)
    if st.empty or fc.empty:
        return pd.DataFrame()
    st = st.dropna(subset=["stock"])
    daily = {k: g["pred"].to_numpy(float) for k, g in fc.groupby(["product_id", "store_id"])}
    rows = []
    for r in st.itertuples(index=False):
        p = daily.get((r.product_id, r.store_id))
        if p is None:
            continue
        cum, mean = np.cumsum(p), float(p.mean())
        if r.stock <= 0:
            left = 0.0
        elif cum[-1] > r.stock:
            i = int(np.argmax(cum > r.stock))
            left = i + (r.stock - (cum[i - 1] if i else 0.0)) / max(p[i], 1e-9)
        else:
            left = len(p) + (r.stock - cum[-1]) / mean if mean > 1e-6 else 999.0
        left = min(float(left), 999.0)
        extra = max(0.0, r.stock - mean * KEEP_DAYS)
        rows.append({**r._asdict(), "per_day": round(mean, 2), "days_left": round(left, 1),
                     "extra": round(extra, 1), "extra_value": round(extra * r.price, 2)})
    return pd.DataFrame(rows)


def attention(db: Session, limit: int = 8, **scope) -> dict:
    req = network_forecast(db)
    c = stock_cover(db, req, **scope)
    empty = {"running_out": [], "excess": [], "counts": {"critical": 0, "soon": 0, "excess": 0}, "extra_value": 0,
             "request_id": req.id if req else None, "stock_known": has_stock(db), "rules": {"soon": SOON_DAYS, "excess": EXCESS_DAYS, "keep": KEEP_DAYS}}
    if c.empty:
        return empty
    out = c[c["days_left"] < c["lead"] + SOON_DAYS].sort_values(["days_left", "per_day"], ascending=[True, False])
    # редкие товары (продаётся меньше штуки в неделю) в излишки не попадают: там запас измеряют штуками, а не днями
    exc = c[(c["days_left"] > EXCESS_DAYS) & (c["per_day"] >= 1 / 7)].sort_values("extra_value", ascending=False)
    keep = ["product_id", "store_id", "sku", "product", "store", "stock", "per_day", "days_left", "lead", "extra",
            "extra_value"]
    critical = int((out["days_left"] < out["lead"]).sum())
    return {**empty, "running_out": out[keep].head(limit).to_dict("records"),
            "excess": exc[keep].head(limit).to_dict("records"),
            "counts": {"critical": critical, "soon": len(out) - critical, "excess": len(exc)},
            "extra_value": round(float(exc["extra_value"].sum()), 2)}


# ------------------------------------------------------------------ чей спрос меняется
def trends(db: Session, fc: pd.DataFrame, price: pd.Series | None, limit: int = 5) -> dict:
    """Товары, у которых прогноз заметнее всего отличается от продаж за последние четыре недели (в день)."""
    end = last_sales_date(db)
    if fc.empty or not end:
        return {"up": [], "down": []}
    rows = db.execute(select(Sale.product_id, Sale.store_id, func.avg(Sale.quantity))
                      .where(Sale.sale_date > end - timedelta(days=28)).group_by(Sale.product_id, Sale.store_id)).all()
    was = {(p, s): float(q) for p, s, q in rows}
    f = fc.assign(price=price if price is not None else 0.0).groupby(["product_id", "store_id"]).agg(
        now=("pred", "mean"), price=("price", "first")).reset_index()
    f["was"] = [was.get(k, 0.0) for k in zip(f["product_id"], f["store_id"])]
    g = f.groupby("product_id").agg(now=("now", "sum"), was=("was", "sum"), price=("price", "mean")).reset_index()
    g = g[g["was"] > 0]
    g["change"] = (g["now"] / g["was"] * 100 - 100).round(1)
    g["delta"] = g["now"] - g["was"]
    g["money"] = (g["delta"] * g["price"]).round(2)
    prods = {p.id: p for p in db.scalars(select(Product))}
    g["sku"], g["product"] = [prods[i].sku for i in g["product_id"]], [prods[i].name for i in g["product_id"]]
    g[["now", "was", "delta"]] = g[["now", "was", "delta"]].round(1)
    cols = ["product_id", "sku", "product", "now", "was", "change", "delta", "money"]
    pick = lambda x, up: x.sort_values("change", ascending=not up)[cols].head(limit).to_dict("records")
    return {"up": pick(g[g["change"] >= 1], True), "down": pick(g[g["change"] <= -1], False),
            "counts": {"up": int((g["change"] >= 5).sum()), "down": int((g["change"] <= -5).sum()), "all": len(g)}}


# ------------------------------------------------------------------ обзор сети
def overview(db: Session, days: int = 90, **scope) -> dict:
    """Продажи вместе с прогнозом, магазины с динамикой и список позиций, требующих внимания."""
    pr = Periods(db, days)
    if not pr.end:
        return {"empty": True}
    start, end = pr.start, pr.end
    df = _sales_df(db, pr.prev_start, end, scope.get("store_id"), scope.get("category_id"),
                   scope.get("store_type"))
    cur, prev = df[df["sale_date"] >= pd.Timestamp(start)], df[df["sale_date"] < pd.Timestamp(start)]
    req = network_forecast(db)
    fc = forecast_frame(db, req, **scope)
    price = None
    if not fc.empty:
        st = series_state(db, **scope).set_index(["product_id", "store_id"])["price"]
        price = pd.Series(pd.MultiIndex.from_frame(fc[["product_id", "store_id"]]).map(st.get), index=fc.index).astype(float).fillna(0)

    before = prev.groupby("store_id")["revenue"].sum()
    stores = []
    total = float(cur["revenue"].sum()) or 1.0
    idx = pd.date_range(start, end, freq="D")
    for sid, g in cur.groupby("store_id"):
        by_day = g.groupby("sale_date")["revenue"].sum().reindex(idx, fill_value=0).to_numpy()
        n = len(by_day) // 7 * 7
        rev, was = float(g["revenue"].sum()), float(before.get(sid, 0))
        so = g["stock_left"].dropna()
        stores.append({"store_id": int(sid), "store": g["store"].iloc[0], "store_type": g["store_type"].iloc[0],
                       "revenue": round(rev, 2), "units": round(float(g["quantity"].sum()), 1),
                       "share": round(rev / total * 100, 1), "change": pr.change(rev, was),
                       "stockout_rate": round(float((so <= 0).mean() * 100), 2) if len(so) else None,
                       "weekly": by_day[-n:].reshape(-1, 7).sum(axis=1).round(1).tolist() if n else []})
    stores.sort(key=lambda s: -s["revenue"])
    was_p = prev.groupby("product_id")["revenue"].sum()
    products = []
    for (pid, sku, name, category), g in cur.groupby(["product_id", "sku", "product", "category"], dropna=False):
        rev = float(g["revenue"].sum())
        by_day = g.groupby("sale_date")["revenue"].sum().reindex(idx, fill_value=0).to_numpy()
        n = len(by_day) // 7 * 7
        products.append({"product_id": int(pid), "sku": sku, "product": name, "category": category,
                         "revenue": round(rev, 2), "quantity": round(float(g["quantity"].sum()), 2),
                         "share": round(rev / total * 100, 1), "change": pr.change(rev, float(was_p.get(pid, 0))),
                         "weekly": by_day[-n:].reshape(-1, 7).sum(axis=1).round(1).tolist() if n else []})
    products.sort(key=lambda p: -p["revenue"])
    active = db.scalar(select(MLModel).where(MLModel.is_active))
    try:
        base = (model_details(active).get("baseline") if active else None) or {}
    except FileNotFoundError:
        base = {}
    return {"period": pr.as_dict(),
            "forecast": {"request_id": req.id if req else None, "horizon": req.horizon_days if req else None,
                         "quantity": _daily_forecast(fc), "revenue": _daily_forecast(fc, price)},
            "stores": stores, "products": products,
            "naive_error": base.get("wape_7d") if active and active.wape_7d is not None else base.get("wape_week"),
            "attention": attention(db, **scope), "trends": trends(db, fc, price)}


# ------------------------------------------------------------------ «Что если»
_effects_cache: dict = {}


def _fe_ols(X: pd.DataFrame, cols: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """МНК с фиксированными эффектами ряда и недели; ошибки кластеризованы по рядам."""
    X = X.copy()
    for _ in range(8):
        for c in ["y", *cols]:
            X[c] -= X.groupby("s")[c].transform("mean")
            X[c] -= X.groupby("w")[c].transform("mean")
    A, y = X[cols].to_numpy(), X["y"].to_numpy()
    inv = np.linalg.pinv(A.T @ A)
    b = inv @ A.T @ y
    e = y - A @ b
    M = np.zeros((len(cols), len(cols)))
    for ix in X.groupby("s").indices.values():
        u = A[ix].T @ e[ix]
        M += np.outer(u, u)
    return b, np.sqrt(np.clip(np.diag(inv @ M @ inv), 0, None))


def effects(db: Session) -> dict:
    """Влияние цены и акции на спрос, оценённое по истории продаж.

    Недельные продажи, цена и доля акционных дней сравниваются с их средним за 8 предыдущих недель того же ряда,
    общие для сети колебания убираются эффектом недели. Так инфляция и сезонность не выдаются за реакцию на цену.
    Оценка категории подтягивается к общей по сети тем сильнее, чем меньше в ней данных."""
    n, last = db.execute(select(func.count(Sale.id), func.max(Sale.sale_date))).one()
    key = (str(db.get_bind().url), current_sector(), n, last)
    if key in _effects_cache:
        return _effects_cache[key]
    df = pd.DataFrame(db.execute(select(Sale.product_id, Sale.store_id, Sale.sale_date, Sale.quantity, Sale.price,
                                        Sale.is_promo, Sale.stock_left, Product.category_id)
                                 .join(Product, Product.id == Sale.product_id)).all(),
                      columns=["p", "st", "date", "q", "price", "pm", "stock", "cat"])
    none = {"price": 0.0, "price_se": 0.0, "promo": 0.0, "promo_se": 0.0, "ok": False, "weeks": 0, "categories": {},
            "price_seen": [0.0, 0.0]}
    if df.empty:
        return none
    df = df[~(pd.to_numeric(df["stock"], errors="coerce") <= 0)].copy()      # дни дефицита скрывают настоящий спрос
    df["price"] = pd.to_numeric(df["price"], errors="coerce")
    df["w"] = (pd.to_datetime(df["date"]) - pd.Timestamp("2000-01-03")).dt.days // 7
    df["s"] = df.groupby(["p", "st"]).ngroup()
    g = df.groupby(["s", "w"]).agg(q=("q", "mean"), price=("price", "mean"), pm=("pm", "mean"), n=("q", "size"),
                                   cat=("cat", "first")).reset_index()
    g = g[(g["n"] >= 4) & (g["price"] > 0)].sort_values(["s", "w"])
    g["y"], g["lp"], g["pm"] = np.log(g["q"] + 0.5), np.log(g["price"]), g["pm"].astype(float)
    for c in ("y", "lp", "pm"):
        g[c] -= g.groupby("s")[c].transform(lambda v: v.rolling(8, min_periods=3).mean().shift(1))
    g = g.dropna(subset=["y", "lp", "pm"])
    if len(g) < 100 or g["lp"].std() < 1e-4:
        return none
    # где отметки об акциях нет, скидка выведена из цены: отдельного влияния акции по таким данным не измерить
    has_promo = g["pm"].std() > 1e-6 and get_setting(db, "dataset").get("promo_known", True)
    cols = ["lp", "pm"] if has_promo else ["lp"]
    b, se = _fe_ols(g, cols)
    out = {"price": float(b[0]), "price_se": float(se[0]), "promo": float(b[1]) if has_promo else 0.0,
           "promo_se": float(se[1]) if has_promo else 0.0, "ok": True, "weeks": int(len(g)), "categories": {},
           "price_seen": [round(float(math.expm1(v)) * 100, 1) for v in g["lp"].quantile([0.05, 0.95])]}
    tau = 0.15
    for cat, x in g.groupby("cat"):
        eff = {k: out[k] for k in ("price", "price_se", "promo", "promo_se")}
        if x["s"].nunique() >= 5:
            cb, cs = _fe_ols(x, cols)
            for j, k in enumerate(["price", "promo"][:len(cols)]):
                w = tau ** 2 / (tau ** 2 + max(float(cs[j]), 0.05) ** 2)
                eff[k] = w * float(cb[j]) + (1 - w) * out[k]
                eff[k + "_se"] = math.sqrt((w * float(cs[j])) ** 2 + ((1 - w) * out[k + "_se"]) ** 2)
        out["categories"][int(cat or 0)] = eff
    for old in [k for k in _effects_cache if k[:2] == key[:2]]:
        _effects_cache.pop(old, None)
    _effects_cache[key] = out
    return out


def scenario(db: Session, price_pct: float = 0.0, promo_days: int = 0, horizon: int = 30, **scope) -> dict:
    """Спрос и выручка при другой цене и/или акции. База – последний прогноз по сети."""
    req = network_forecast(db)
    fc = forecast_frame(db, req, **scope)
    if fc.empty:
        raise ValueError("Сначала постройте прогноз по всей сети: сценарий считается от него")
    fc = fc[fc["date"] < fc["date"].min() + pd.Timedelta(days=horizon)]
    eff = effects(db)
    st = series_state(db, **scope)
    df = fc.merge(st[["product_id", "store_id", "stock", "price", "sku", "product", "category_id"]],
                  on=["product_id", "store_id"], how="left")
    df["price"], df["category_id"] = df["price"].fillna(0.0), df["category_id"].fillna(0).astype(int)
    day = (df["date"] - df["date"].min()).dt.days
    on_promo = (day < promo_days).astype(float).to_numpy()
    cat = lambda k: df["category_id"].map(lambda c: eff["categories"].get(c, eff)[k]).to_numpy(float)
    e, es, m, ms = cat("price"), cat("price_se"), cat("promo"), cat("promo_se")
    pred, price = df["pred"].to_numpy(float), df["price"].to_numpy(float)

    def total(pct: float, z: float = 0.0, promo=on_promo):
        """z – отклонение обоих эффектов в стандартных ошибках (границы диапазона)."""
        lp = math.log1p(pct / 100)
        sign = -1.0 if pct < 0 else 1.0
        q = pred * np.exp((e + sign * z * es) * lp + (m + z * ms) * promo)
        return q, q * price * (1 + pct / 100)

    q1, r1 = total(price_pct)
    lo, hi = total(price_pct, -1.96), total(price_pct, 1.96)
    r0 = pred * price
    pct = lambda a, b: round((float(a) / float(b) - 1) * 100, 1) if float(b) else None
    grid = [round(x, 1) for x in np.arange(-30, 30.1, 5)]
    curve = {"price": grid, "demand": [], "revenue": [], "low": [], "high": []}
    for g in grid:
        q, r = total(g)
        curve["demand"].append(pct(q.sum(), pred.sum()))
        curve["revenue"].append(pct(r.sum(), r0.sum()))
        curve["low"].append(pct(total(g, -1.96)[1].sum(), r0.sum()))
        curve["high"].append(pct(total(g, 1.96)[1].sum(), r0.sum()))

    df = df.assign(q1=q1, r0=r0, r1=r1)
    d = df.groupby("date")[["pred", "q1", "r0", "r1"]].sum().round(2)
    s = df.groupby(["product_id", "store_id"]).agg(q0=("pred", "sum"), q1=("q1", "sum"), stock=("stock", "first"))
    s["stock"] = pd.to_numeric(s["stock"], errors="coerce")
    short0, short1 = int((s["q0"] > s["stock"]).sum()), int((s["q1"] > s["stock"]).sum())
    need = float((s["q1"] - np.maximum(s["q0"], s["stock"].fillna(0))).clip(lower=0).sum())
    items = df.groupby(["product_id", "sku", "product"])[["pred", "q1", "r0", "r1"]].sum().reset_index()
    items["delta"] = items["r1"] - items["r0"]
    items = items.reindex(items["delta"].abs().sort_values(ascending=False).index)
    return {
        "request_id": req.id, "horizon": int(day.max() + 1), "price_pct": price_pct, "promo_days": promo_days,
        "daily": {"dates": [x.date().isoformat() for x in d.index], "base": d["pred"].tolist(), "scenario": d["q1"].tolist(),
                  "base_revenue": d["r0"].tolist(), "scenario_revenue": d["r1"].tolist()},
        "totals": {"units": round(float(pred.sum()), 1), "units_new": round(float(q1.sum()), 1),
                   "units_pct": pct(q1.sum(), pred.sum()), "revenue": round(float(r0.sum()), 2),
                   "revenue_new": round(float(r1.sum()), 2), "revenue_pct": pct(r1.sum(), r0.sum()),
                   "units_range": [pct(lo[0].sum(), pred.sum()), pct(hi[0].sum(), pred.sum())],
                   "revenue_range": [pct(lo[1].sum(), r0.sum()), pct(hi[1].sum(), r0.sum())]},
        "curve": curve,
        "shortage": {"stock_known": has_stock(db), "series": len(s), "base": short0, "scenario": short1,
                     "extra_units": round(need, 1)},
        "effects": {"ok": eff["ok"], "weeks": eff["weeks"], "price": round(float(np.average(e, weights=pred + 1e-9)), 3),
                    "price_se": round(float(np.average(es, weights=pred + 1e-9)), 3),
                    "promo_pct": round(math.expm1(float(np.average(m, weights=pred + 1e-9))) * 100, 1),
                    "price_seen": eff["price_seen"]},
        "products": items.head(12).round(2).to_dict("records"),
    }


# ------------------------------------------------------------------ ABC/XYZ
XYZ = (0.35, 0.6)       # границы коэффициента вариации недельных продаж
ADVICE = {
    "AX": "Приносят основную выручку и продаются ровно. Держать всегда в наличии, заказывать автоматически.",
    "AY": "Важные товары с колебаниями спроса. Держать увеличенный страховой запас, следить за сезоном.",
    "AZ": "Важные, но непредсказуемые. Заказывать чаще и меньшими партиями, проверять прогноз вручную.",
    "BX": "Стабильные товары середины. Подходит автоматический заказ с обычным запасом.",
    "BY": "Средняя выручка и умеренные колебания. Заказ по прогнозу, запас обычный.",
    "BZ": "Средняя выручка, рваный спрос. Небольшие партии, запас без лишнего.",
    "CX": "Малая выручка, ровный спрос. Редкие заказы крупнее, чтобы не тратить на них время.",
    "CY": "Малая выручка и колебания. Минимальный запас.",
    "CZ": "Кандидаты на вывод: малая выручка и непредсказуемый спрос. Возить под заказ или убрать.",
}


def abc_xyz(db: Session, days: int = 365, level: str = "product", **scope) -> dict:
    """ABC – доля в выручке (80 / 15 / 5 %), XYZ – устойчивость недельных продаж (коэффициент вариации)."""
    end = last_sales_date(db)
    if not end:
        return {"items": [], "matrix": {}, "days": days}
    first_day = db.scalar(select(func.min(Sale.sale_date)))
    weeks = max(min(days, (end - first_day).days + 1) // 7, 4)
    start = end - timedelta(days=weeks * 7 - 1)
    df = _sales_df(db, start, end, scope.get("store_id"), scope.get("category_id"), scope.get("store_type"))
    if df.empty:
        return {"items": [], "matrix": {}, "days": days}
    keys = ["product_id", "sku", "product", "category"] + (["store_id", "store"] if level == "series" else [])
    df["week"] = (df["sale_date"] - pd.Timestamp(start)).dt.days // 7
    wk = df.pivot_table(index=keys, columns="week", values="quantity", aggfunc="sum").reindex(columns=range(weeks))
    tot = df.groupby(keys).agg(revenue=("revenue", "sum"), units=("quantity", "sum")).reindex(wk.index)
    # в неделе с пропусками в источнике продажи приводятся к полной неделе, иначе пропуск выглядел бы колебанием спроса
    known = pd.DatetimeIndex(db.scalars(select(Sale.sale_date).where(Sale.sale_date >= start).distinct()).all())
    per_week = pd.Series((known - pd.Timestamp(start)).days // 7).value_counts().reindex(range(weeks)).to_numpy(float)
    rows = wk.to_numpy(float) * (7 / per_week)
    cv = []
    for r in rows:
        # недели до первой продажи не считаем: товар ещё не продавался; пропуски внутри – ноль продаж
        first = int(np.argmax(~np.isnan(r)))
        v = np.nan_to_num(r[first:])
        cv.append(float(v.std() / v.mean()) if len(v) >= 4 and v.mean() > 0 else float("nan"))
    t = tot.reset_index().assign(cv=cv, weekly=[np.nan_to_num(r[-26:]).round(1).tolist() for r in rows])
    t = t[t["revenue"] > 0].sort_values("revenue", ascending=False).reset_index(drop=True)
    share = t["revenue"] / t["revenue"].sum() * 100
    before = share.cumsum() - share                       # доля до этого товара: первый товар всегда A
    t["share"], t["abc"] = share.round(2), np.where(before < 80, "A", np.where(before < 95, "B", "C"))
    t["xyz"] = np.where(t["cv"] <= XYZ[0], "X", np.where(t["cv"] <= XYZ[1], "Y", "Z"))
    t["cls"] = t["abc"] + t["xyz"]
    t["cv"] = (t["cv"] * 100).round(1)
    m = t.groupby("cls").agg(count=("cls", "size"), share=("share", "sum")).round(1)
    items = t.round(2).astype(object).where(t.notna(), None).to_dict("records")
    return {"items": items, "days": weeks * 7, "limits": {"abc": [80, 95], "xyz": [round(x * 100) for x in XYZ]},
            "matrix": {c: {"count": int(m.at[c, "count"]) if c in m.index else 0,
                           "share": float(m.at[c, "share"]) if c in m.index else 0.0, "advice": a}
                       for c, a in ADVICE.items()}}


def abc_table(db: Session, days: int = 365, level: str = "product", **scope) -> pd.DataFrame:
    """Таблица ABC/XYZ для выгрузки в файл."""
    items = abc_xyz(db, days, level, **scope)["items"]
    names = {"sku": "Артикул", "product": "Товар", "category": "Категория", "store": "Магазин", "revenue": "Выручка",
             "units": "Продано, ед.", "share": "Доля выручки, %", "cv": "Колебания спроса, %", "cls": "Класс"}
    df = pd.DataFrame(items)
    return df[[c for c in names if c in df.columns]].rename(columns=names) if len(df) else pd.DataFrame(columns=list(names.values()))


# ------------------------------------------------------------------ карточка товара
def product_card(db: Session, product_id: int, store_id: int | None = None) -> dict:
    p = db.get(Product, product_id)
    if not p:
        raise LookupError("Товар не найден")
    end = last_sales_date(db)
    q = select(Sale.sale_date, Sale.store_id, Sale.quantity, Sale.revenue, Sale.price, Sale.is_promo,
               Sale.stock_left).where(Sale.product_id == product_id).order_by(Sale.sale_date)
    df = pd.DataFrame(db.execute(q).all(), columns=["date", "store_id", "q", "rev", "price", "promo", "stock"])
    cat = db.get(Category, p.category_id) if p.category_id else None
    info = {"id": p.id, "sku": p.sku, "name": p.name, "category": cat.name if cat else None, "unit": p.unit}
    if df.empty:
        return {"product": info, "empty": True}
    df["date"] = pd.to_datetime(df["date"])
    df["price"] = pd.to_numeric(df["price"], errors="coerce").fillna(df["rev"] / df["q"].where(df["q"] > 0))
    all_stores = df
    if store_id:
        df = df[df["store_id"] == store_id]
        if df.empty:
            return {"product": info, "empty": True}
    E = pd.Timestamp(end)
    last90, prev90 = df[df["date"] > E - pd.Timedelta(days=90)], df[(df["date"] <= E - pd.Timedelta(days=90)) &
                                                                    (df["date"] > E - pd.Timedelta(days=180))]
    # недели считаются от последнего дня данных назад, чтобы последняя неделя была полной
    df = df.assign(week=E - pd.to_timedelta((E - df["date"]).dt.days // 7 * 7 + 6, unit="D"))
    wk = df.groupby("week").agg(q=("q", "sum"), price=("price", "mean"), promo=("promo", "mean")).iloc[-105:]
    wk = wk.reindex(pd.date_range(wk.index.min(), wk.index.max(), freq="7D"))
    wk["q"], wk["price"], wk["promo"] = wk["q"].fillna(0), wk["price"].ffill(), wk["promo"].fillna(0)

    day = df.groupby("date")["q"].sum()
    hist = day.reindex(pd.date_range(max(day.index.min(), E - pd.Timedelta(days=89)), E), fill_value=0)
    # сезонность: месяц сравнивается со средним своего года, чтобы рост продаж не выдавался за сезон
    known = pd.DatetimeIndex(db.scalars(select(Sale.sale_date).distinct()).all())
    full = day.reindex(pd.date_range(day.index.min(), E), fill_value=0)
    full = full[full.index.isin(known)]                  # без дней, за которые в источнике нет данных
    roll = full.rolling(365, center=True, min_periods=180).mean()
    ratio = (full / roll.where(roll > 0)).dropna()
    month = ratio.groupby(ratio.index.month).agg(["mean", "size"])
    if len(full) < 360:
        month = month.iloc[:0]                           # меньше года данных: сезон от роста продаж не отличить
    season = [round(float(month["mean"].get(m)) * 100, 1) if month["size"].get(m, 0) >= 20 else None for m in range(1, 13)]
    wd = full[-364:].groupby(full[-364:].index.day_of_week).mean()
    weekday = [round(float(wd.get(i, 0) / wd.mean() * 100), 1) if wd.mean() else None for i in range(7)]

    req = network_forecast(db)
    fc = forecast_frame(db, req, product_id=product_id, store_id=store_id)
    cover = stock_cover(db, req, product_id=product_id)
    stores = {s.id: s for s in db.scalars(select(Store))}
    rows = []
    recent = all_stores[all_stores["date"] > E - pd.Timedelta(days=90)]
    idx = pd.date_range(E - pd.Timedelta(days=83), E)
    for sid, g in recent.groupby("store_id"):
        c = cover[cover["store_id"] == sid].iloc[0] if len(cover) and (cover["store_id"] == sid).any() else None
        d = g.groupby("date")["q"].sum().reindex(idx, fill_value=0).to_numpy()
        rows.append({"store_id": int(sid), "store": stores[sid].name, "store_type": stores[sid].store_type,
                     "store_type_name": store_type_name(stores[sid].store_type), "units": round(float(g["q"].sum()), 1),
                     "revenue": round(float(g["rev"].sum()), 2), "stock": float(c["stock"]) if c is not None else None,
                     "days_left": float(c["days_left"]) if c is not None else None,
                     "lead": int(c["lead"]) if c is not None else None,
                     "weekly": d.reshape(-1, 7).sum(axis=1).round(1).tolist()})
    rows.sort(key=lambda r: -r["units"])
    mine = [r for r in rows if not store_id or r["store_id"] == store_id]
    stock = sum(r["stock"] for r in mine if r["stock"] is not None) if any(r["stock"] is not None for r in mine) else None
    fdaily = _daily_forecast(fc)
    per_day = float(np.mean(fdaily["pred"])) if fdaily["pred"] else None
    units, was = float(last90["q"].sum()), float(prev90["q"].sum())
    pr = Periods(db, 90)
    abc = abc_xyz(db, 365)
    cls = next((i for i in abc["items"] if i["product_id"] == product_id), None)
    eff = effects(db)
    ce = eff["categories"].get(int(p.category_id or 0), eff)
    prices = last90["price"].dropna()
    return {
        "product": info, "store_id": store_id,
        "cards": {"units": round(units, 1), "units_change": pr.change(units, was), "days": pr.days, "per_day": round(units / pr.n, 1),
                  "stock_known": has_stock(db),
                  "revenue": round(float(last90["rev"].sum()), 2), "price": round(float(prices.iloc[-1]), 2) if len(prices) else p.price,
                  "price_min": round(float(prices.min()), 2) if len(prices) else None,
                  "price_max": round(float(prices.max()), 2) if len(prices) else None, "stock": stock,
                  "days_left": round(stock / per_day, 1) if stock is not None and per_day else None,
                  "forecast": round(sum(fdaily["pred"]), 1), "horizon": len(fdaily["pred"])},
        "history": {"dates": [d.date().isoformat() for d in hist.index],
                    "quantity": [round(float(v), 2) if d in known else None for d, v in hist.items()]},
        "forecast": fdaily,
        "weekly": {"dates": [d.date().isoformat() for d in wk.index], "quantity": wk["q"].round(1).tolist(),
                   "price": [round(float(v), 2) if pd.notna(v) else None for v in wk["price"]],
                   "promo": [bool(v > 0.2) for v in wk["promo"]]},
        "season": season, "weekday": weekday, "stores": rows,
        "class": {"code": cls["cls"], "advice": ADVICE[cls["cls"]], "cv": cls["cv"], "share": cls["share"],
                  "days": abc["days"]} if cls else None,
        "effects": {"ok": eff["ok"], "price": round(ce["price"], 2), "promo_pct": round(math.expm1(ce["promo"]) * 100, 1)},
    }
