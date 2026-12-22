"""Обзор сети, «Что если», ассортимент ABC/XYZ и карточка товара."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..security import Principal, require_roles
from ..services import analytics as an
from ..services import reports as rep
from ..services.audit import audit

router = APIRouter(prefix="/api/v1/analytics", tags=["Аналитика"])
VIEW = ("manager", "analyst", "executive")


class ScenarioIn(BaseModel):
    price_pct: float = Field(0, ge=-50, le=50, description="Изменение цены, %")
    promo_days: int = Field(0, ge=0, le=90, description="Сколько первых дней идёт акция")
    horizon: int = Field(30, ge=7, le=90)
    store_id: int | None = None
    store_type: str | None = None
    category_id: int | None = None
    product_id: int | None = None


@router.get("/overview", summary="Обзор сети: продажи и прогноз, магазины, позиции, требующие внимания")
def overview(days: int = Query(90, ge=7, le=1100), store_id: int | None = None, category_id: int | None = None,
             store_type: str | None = None, principal: Principal = Depends(require_roles(*VIEW)),
             db: Session = Depends(get_db)):
    return an.overview(db, days, store_id=store_id, category_id=category_id, store_type=store_type)


@router.get("/attention", summary="Что скоро закончится и где лишний запас")
def attention(limit: int = Query(50, ge=1, le=500), store_id: int | None = None, category_id: int | None = None,
              store_type: str | None = None, principal: Principal = Depends(require_roles(*VIEW)),
              db: Session = Depends(get_db)):
    return an.attention(db, limit, store_id=store_id, category_id=category_id, store_type=store_type)


@router.post("/scenario", summary="«Что если»: спрос и выручка при другой цене или акции")
def scenario(body: ScenarioIn, principal: Principal = Depends(require_roles(*VIEW)), db: Session = Depends(get_db)):
    try:
        return an.scenario(db, body.price_pct, body.promo_days, body.horizon, store_id=body.store_id,
                           store_type=body.store_type, category_id=body.category_id, product_id=body.product_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.get("/assortment", summary="ABC/XYZ-анализ ассортимента (format – выгрузка файлом)")
def assortment(days: int = Query(365, ge=28, le=1100), level: Literal["product", "series"] = "product",
               store_id: int | None = None, category_id: int | None = None, store_type: str | None = None,
               format: Literal["xlsx", "pdf", "csv"] | None = None,
               principal: Principal = Depends(require_roles(*VIEW)), db: Session = Depends(get_db)):
    scope = {"store_id": store_id, "category_id": category_id, "store_type": store_type}
    if not format:
        return an.abc_xyz(db, days, level, **scope)
    data, mime = rep.export(an.abc_table(db, days, level, **scope), format, "ABC/XYZ-анализ ассортимента")
    audit(db, principal, "report.export", f"assortment {format}")
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="assortment.{format}"'})


@router.get("/products/{product_id}", summary="Карточка товара")
def product(product_id: int, store_id: int | None = None, principal: Principal = Depends(require_roles(*VIEW)),
            db: Session = Depends(get_db)):
    try:
        return an.product_card(db, product_id, store_id)
    except LookupError as exc:
        raise HTTPException(404, str(exc))
