"""Направления: список для переключателя и краткая сводка по каждому."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import MLModel, Product, Sale, Store
from ..sectors import SECTORS, use_sector
from ..security import Principal, require_roles
from ..services.reports import model_error
from ..services.settings_store import get_setting

router = APIRouter(prefix="/api/v1/sectors", tags=["Направления"])


@router.get("", summary="Направления бизнеса: набор данных, период, точность активной модели")
def sectors(principal: Principal = Depends(require_roles("analyst", "manager", "executive", allow_api_key=True)),
            db: Session = Depends(get_db)):
    """Остальные методы работают с одним направлением: его задаёт заголовок `X-Sector` или параметр `sector`."""
    out = []
    for code, cfg in SECTORS.items():
        with use_sector(code):
            dmin, dmax, rows = db.execute(select(func.min(Sale.sale_date), func.max(Sale.sale_date),
                                                 func.count(Sale.id))).one()
            err = model_error(db.scalar(select(MLModel).where(MLModel.is_active)))
            ds = get_setting(db, "dataset")
            out.append({"code": code, "name": cfg["name"], "icon": cfg["icon"], "rows": rows, "date_from": dmin,
                        "date_to": dmax, "products": db.scalar(select(func.count(Product.id))),
                        "stores": db.scalar(select(func.count(Store.id))),
                        "accuracy": round(max(0.0, 100 - err), 1) if err is not None else None,
                        "dataset": {k: ds.get(k) for k in ("name", "url", "license")}})
    return out
