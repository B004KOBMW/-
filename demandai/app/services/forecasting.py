"""Построение прогноза (FR-06) и рекомендаций по закупкам (FR-07)."""
from __future__ import annotations

import math
import time
from datetime import date, timedelta

import numpy as np
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from ..ml.base import RHO_DAYS, Z95, spread
from ..ml.dataset import load_series
from ..ml.registry import load_artifact
from ..models import ForecastRequest, ForecastResult, MLModel, Product, Recommendation
from .settings_store import get_setting

HORIZONS = (7, 14, 30, 90)


def _z(service_level: float) -> float:
    from statistics import NormalDist
    return NormalDist().inv_cdf(min(max(service_level, 0.5), 0.999))


def run_forecast(db: Session, req: ForecastRequest, with_recommendations: bool = True) -> ForecastRequest:
    t0 = time.time()
    req.status = "running"
    db.commit()
    try:
        rec = db.get(MLModel, req.model_id) if req.model_id else db.scalar(select(MLModel).where(MLModel.is_active))
        if not rec:
            raise ValueError("Нет активной модели. Аналитик должен обучить и активировать модель.")
        req.model_id = rec.id
        model = load_artifact(rec)["model"]
        data = load_series(db, store_id=req.store_id, product_ids=req.product_ids, category_id=req.category_id,
                           store_type=req.store_type)
        H = int(req.horizon_days)
        P = model.predict(data, None, H)
        iv = model.intervals(data, P)
        start = (data.last_date + timedelta(days=1)).date()
        req.start_date = start
        dates = [start + timedelta(days=i) for i in range(H)]
        rows = []
        for i, (pid, sid) in enumerate(data.keys):
            for h, d in enumerate(dates):
                rows.append(dict(request_id=req.id, product_id=pid, store_id=sid, forecast_date=d,
                                 predicted_qty=round(float(P[i, h]), 3),
                                 lower_80=round(float(iv["lower_80"][i, h]), 3),
                                 upper_80=round(float(iv["upper_80"][i, h]), 3),
                                 lower_95=round(float(iv["lower_95"][i, h]), 3),
                                 upper_95=round(float(iv["upper_95"][i, h]), 3)))
        db.execute(delete(ForecastResult).where(ForecastResult.request_id == req.id))
        for i in range(0, len(rows), 5000):
            db.execute(insert(ForecastResult), rows[i:i + 5000])
        if with_recommendations:
            build_recommendations(db, req, data, P, iv, start)
        req.status = "done"
        req.message = f"Рядов: {data.n_series}, точек прогноза: {len(rows)}"
    except Exception as exc:  # noqa: BLE001
        req.status, req.message = "error", str(exc)
    req.duration_sec = round(time.time() - t0, 2)
    db.commit()
    return req


def build_recommendations(db: Session, req: ForecastRequest, data, P, iv, start: date) -> None:
    """Рекомендуемый заказ = спрос за период покрытия + страховой запас − текущий остаток.

    * страховой запас SS = z(уровень сервиса) · √(Σ σ² за срок поставки);
    * точка заказа ROP = спрос за срок поставки + SS;
    * дата заказа – день, когда прогнозный остаток опускается до ROP (с учётом срока поставки);
    * для скоропортящихся товаров период покрытия ограничен сроком годности.
    """
    cfg = get_setting(db, "replenishment")
    z = _z(float(cfg["service_level"]))
    products = {p.id: p for p in db.scalars(select(Product))}
    db.execute(delete(Recommendation).where(Recommendation.request_id == req.id))
    H = P.shape[1]
    sigma = (iv["upper_95"] - P) / Z95
    for i, (pid, sid) in enumerate(data.keys):
        prod = products[pid]
        lt = max(int(prod.lead_time_days or cfg["default_lead_time"]), 1)
        coverage = H
        if prod.shelf_life:
            coverage = min(coverage, max(int(prod.shelf_life), 1))
        coverage = max(min(coverage, H), 1)
        lt_eff = min(lt, H)
        demand_lt = float(P[i, :lt_eff].sum())
        ss = z * float(spread((sigma[i, :lt_eff] ** 2).sum(), sigma[i, :lt_eff].sum(), RHO_DAYS))
        rop = demand_lt + ss
        stock = float(data.stock[i])
        demand_cov = float(P[i, :coverage].sum())
        qty = max(0.0, demand_cov + ss - stock)
        pack = max(int(prod.pack_size or 1), 1)
        qty = math.ceil(qty / pack) * pack if qty > 0 else 0
        # дата заказа: когда остаток (с учётом прогноза) достигнет точки заказа
        proj = stock - np.cumsum(P[i])
        below = np.where(proj <= rop)[0]
        day_idx = 0 if stock <= rop else (int(below[0]) if len(below) else H - 1)
        order_date = start + timedelta(days=max(0, day_idx))
        db.add(Recommendation(request_id=req.id, product_id=pid, store_id=sid, current_stock=round(stock, 2),
                              forecast_demand=round(demand_cov, 2), safety_stock=round(ss, 2),
                              reorder_point=round(rop, 2), recommended_qty=qty, final_qty=qty,
                              order_date=order_date, coverage_days=coverage, status="new"))
