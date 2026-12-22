from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..ml.base import RHO_DAYS, RHO_SERIES, spread
from ..ml.registry import backtest_series
from ..models import ForecastRequest, ForecastResult, MLModel, Product, Recommendation, Sale, Store
from ..security import Principal, require_roles
from ..services import reports as rep
from ..services.audit import audit
from ..services.forecasting import run_forecast
from ..services.integrations import send_to_erp

router = APIRouter(prefix="/api/v1", tags=["Прогнозы и рекомендации"])
VIEW = ("manager", "analyst", "executive")
MAKE = ("manager", "analyst")


class ForecastIn(BaseModel):
    horizon_days: int = Field(30, ge=1, le=365)
    store_id: int | None = None
    store_type: str | None = None
    category_id: int | None = None
    product_ids: list[int] | None = None
    model_id: int | None = None
    with_recommendations: bool = True


class RecUpdate(BaseModel):
    final_qty: float | None = Field(default=None, ge=0)
    status: str | None = None  # approved | rejected | new
    comment: str | None = None


class SendIn(BaseModel):
    ids: list[int]


def _req_out(r: ForecastRequest) -> dict:
    return {"id": r.id, "horizon_days": r.horizon_days, "store_id": r.store_id, "store_type": r.store_type,
            "category_id": r.category_id,
            "product_ids": r.product_ids, "model": r.model.name if r.model else None, "status": r.status,
            "message": r.message, "start_date": r.start_date, "duration_sec": r.duration_sec,
            "created_at": r.created_at}


@router.post("/forecasts", summary="Создание запроса на прогноз")
def create_forecast(body: ForecastIn, principal: Principal = Depends(require_roles(*MAKE, allow_api_key=True)),
                    db: Session = Depends(get_db)):
    req = ForecastRequest(user_id=principal.id, model_id=body.model_id, store_id=body.store_id,
                          store_type=body.store_type or None, category_id=body.category_id, product_ids=body.product_ids or None,
                          horizon_days=body.horizon_days, status="new")
    db.add(req)
    db.commit()
    run_forecast(db, req, with_recommendations=body.with_recommendations)
    audit(db, principal, "forecast.create", f"#{req.id}: горизонт {req.horizon_days} дн., {req.status}")
    if req.status == "error":
        raise HTTPException(400, req.message)
    return _req_out(req)


@router.get("/forecasts", summary="Список запросов на прогноз")
def list_forecasts(principal: Principal = Depends(require_roles(*VIEW)), db: Session = Depends(get_db)):
    return [_req_out(r) for r in db.scalars(select(ForecastRequest).order_by(ForecastRequest.id.desc()).limit(50))]


@router.get("/forecasts/{req_id}", summary="Получение результатов прогноза")
def get_forecast(req_id: int, product_id: int | None = None, store_id: int | None = None,
                 history_days: int = 120, principal: Principal = Depends(require_roles(*VIEW, allow_api_key=True)),
                 db: Session = Depends(get_db)):
    req = db.get(ForecastRequest, req_id)
    if not req:
        raise HTTPException(404, "Прогноз не найден")
    base = select(ForecastResult).where(ForecastResult.request_id == req_id)
    if product_id:
        base = base.where(ForecastResult.product_id == product_id)
    if store_id:
        base = base.where(ForecastResult.store_id == store_id)
    rows = db.scalars(base).all()
    # агрегирование по дате; границы складываются с учётом того, что ошибки разных товаров частично связаны
    agg: dict = {}
    for r in rows:
        a = agg.setdefault(r.forecast_date, {"p": 0.0, "act": None, **{k: [0.0, 0.0] for k in ("l80", "u80", "l95", "u95")}})
        a["p"] += r.predicted_qty
        for k, d in (("u80", r.upper_80 - r.predicted_qty), ("l80", r.predicted_qty - r.lower_80),
                     ("u95", r.upper_95 - r.predicted_qty), ("l95", r.predicted_qty - r.lower_95)):
            a[k][0] += d ** 2
            a[k][1] += d
        if r.actual_qty is not None:
            a["act"] = (a["act"] or 0) + r.actual_qty
    dates = sorted(agg)
    lower = lambda k: [round(max(agg[d]["p"] - spread(*agg[d][k], RHO_SERIES), 0), 2) for d in dates]
    upper = lambda k: [round(agg[d]["p"] + spread(*agg[d][k], RHO_SERIES), 2) for d in dates]
    chart = {"dates": [d.isoformat() for d in dates],
             "pred": [round(agg[d]["p"], 2) for d in dates],
             "lower_80": lower("l80"), "upper_80": upper("u80"), "lower_95": lower("l95"), "upper_95": upper("u95"),
             "actual": [agg[d]["act"] for d in dates]}

    # история продаж по тем же рядам
    keys = {(r.product_id, r.store_id) for r in rows}
    hist = {"dates": [], "quantity": []}
    if keys and req.start_date:
        hq = (select(Sale.sale_date, func.sum(Sale.quantity))
              .where(Sale.sale_date >= req.start_date - timedelta(days=history_days),
                     Sale.product_id.in_({k[0] for k in keys}), Sale.store_id.in_({k[1] for k in keys}))
              .group_by(Sale.sale_date).order_by(Sale.sale_date))
        hr = db.execute(hq).all()
        sold = dict(hr)
        if sold:
            # дни без данных остаются на графике разрывом, а не склеиваются
            first, days = min(sold), (max(sold) - min(sold)).days + 1
            span = [first + timedelta(days=i) for i in range(days)]
            hist = {"dates": [d.isoformat() for d in span],
                    "quantity": [round(sold[d], 2) if d in sold else None for d in span]}

    # итог по рядам (таблица)
    prods = {p.id: p for p in db.scalars(select(Product))}
    stores = {s.id: s for s in db.scalars(select(Store))}
    per = {}
    for r in db.scalars(select(ForecastResult).where(ForecastResult.request_id == req_id)
                        .order_by(ForecastResult.forecast_date)):
        e = per.setdefault((r.product_id, r.store_id), {"pred": 0.0, "u95": [0.0, 0.0], "daily": []})
        e["daily"].append(round(r.predicted_qty, 1))
        e["pred"] += r.predicted_qty
        e["u95"][0] += (r.upper_95 - r.predicted_qty) ** 2
        e["u95"][1] += r.upper_95 - r.predicted_qty
    # продажи каждого ряда за столько же дней до прогноза (не больше 90): мини-график и сравнение уровней
    before: dict = {}
    if per and req.start_date:
        since = req.start_date - timedelta(days=min(req.horizon_days, 90))
        for pid, sid, q in db.execute(
                select(Sale.product_id, Sale.store_id, Sale.quantity)
                .where(Sale.sale_date >= since, Sale.sale_date < req.start_date).order_by(Sale.sale_date)):
            before.setdefault((pid, sid), []).append(q)

    def change(key, v) -> float | None:
        past = before.get(key)
        if not past or sum(past) <= 0:
            return None
        return round((v["pred"] / len(v["daily"])) / (sum(past) / len(past)) * 100 - 100, 1)

    table = [{"product_id": pid, "store_id": sid, "sku": prods[pid].sku, "product": prods[pid].name,
              "store": stores[sid].name, "total_pred": round(v["pred"], 1),
              "total_lower_95": round(max(v["pred"] - spread(*v["u95"], RHO_DAYS), 0), 1),
              "total_upper_95": round(v["pred"] + spread(*v["u95"], RHO_DAYS), 1),
              "change_pct": change((pid, sid), v), "history": before.get((pid, sid), []), "daily": v["daily"]}
             for (pid, sid), v in sorted(per.items(), key=lambda kv: (prods[kv[0][0]].sku, kv[0][1]))]

    backtest = None
    if product_id and req.model_id:
        model = db.get(MLModel, req.model_id)
        try:
            backtest = backtest_series(model, product_id, store_id)
        except FileNotFoundError:
            backtest = None
    return {"request": _req_out(req), "chart": chart, "history": hist, "series": table, "backtest": backtest}


# ---------------------------------------------------------------- рекомендации
def _rec_out(r: Recommendation) -> dict:
    return {"id": r.id, "request_id": r.request_id, "product_id": r.product_id, "sku": r.product.sku,
            "product": r.product.name, "unit": r.product.unit, "store_id": r.store_id, "store": r.store.name,
            "store_type": r.store.store_type, "category": r.product.category.name if r.product.category else None,
            "current_stock": r.current_stock, "forecast_demand": r.forecast_demand,
            "safety_stock": r.safety_stock, "reorder_point": r.reorder_point,
            "recommended_qty": r.recommended_qty, "final_qty": r.final_qty, "order_date": r.order_date,
            "coverage_days": r.coverage_days, "status": r.status, "comment": r.comment}


@router.get("/recommendations", summary="Рекомендации по закупкам")
def recommendations(request_id: int | None = None, status: str | None = None, store_id: int | None = None,
                    store_type: str | None = None, principal: Principal = Depends(require_roles(*VIEW)), db: Session = Depends(get_db)):
    if request_id is None:
        request_id = db.scalar(select(func.max(Recommendation.request_id)))
    q = select(Recommendation).where(Recommendation.request_id == request_id)
    if status:
        q = q.where(Recommendation.status == status)
    if store_id:
        q = q.where(Recommendation.store_id == store_id)
    if store_type:
        q = q.where(Recommendation.store_id.in_(select(Store.id).where(Store.store_type == store_type)))
    return {"request_id": request_id, "stock_known": rep.has_stock(db),
            "items": [_rec_out(r) for r in db.scalars(q.order_by(Recommendation.order_date,
                                                                 Recommendation.product_id))]}


@router.patch("/recommendations/{rec_id}", summary="Корректировка и утверждение рекомендации")
def update_recommendation(rec_id: int, body: RecUpdate, principal: Principal = Depends(require_roles("manager")),
                          db: Session = Depends(get_db)):
    r = db.get(Recommendation, rec_id)
    if not r:
        raise HTTPException(404, "Рекомендация не найдена")
    if r.status == "sent":
        raise HTTPException(400, "Заказ уже передан в ERP")
    if body.final_qty is not None:
        r.final_qty = body.final_qty
    if body.status:
        if body.status not in {"approved", "rejected", "new"}:
            raise HTTPException(400, "Статус: approved, rejected или new")
        r.status = body.status
        r.approved_by = principal.id if body.status == "approved" else None
    if body.comment is not None:
        r.comment = body.comment
    db.commit()
    audit(db, principal, "recommendation.update", f"#{r.id} {r.product.sku}: {r.final_qty} ({r.status})")
    return _rec_out(r)


@router.post("/recommendations/send", summary="Передача утверждённых заказов в ERP")
def send_recommendations(body: SendIn, principal: Principal = Depends(require_roles("manager")),
                         db: Session = Depends(get_db)):
    recs = [r for r in db.scalars(select(Recommendation).where(Recommendation.id.in_(body.ids)))
            if r.status == "approved" and r.final_qty > 0]
    if not recs:
        raise HTTPException(400, "Нет утверждённых рекомендаций с ненулевым количеством")
    try:
        res = send_to_erp(db, recs)
    except Exception as exc:  # noqa: BLE001
        audit(db, principal, "erp.send_failed", str(exc), level="error")
        raise HTTPException(502, f"ERP недоступна: {exc}")
    audit(db, principal, "erp.send", f"{res['sent']} позиций → {res['target']}")
    return res


# ---------------------------------------------------------------- экспорт прогноза/рекомендаций
@router.get("/forecasts/{req_id}/export", summary="Экспорт прогноза (xlsx, csv, pdf)")
def export_forecast(req_id: int, format: str = "xlsx", principal: Principal = Depends(require_roles(*VIEW)),
                    db: Session = Depends(get_db)):
    df = rep.forecast_table(db, req_id)
    data, mime = rep.export(df, format, f"Прогноз спроса №{req_id}")
    audit(db, principal, "report.export", f"forecast #{req_id} {format}")
    return Response(data, media_type=mime,
                    headers={"Content-Disposition": f'attachment; filename="forecast_{req_id}.{format}"'})
