from __future__ import annotations

from datetime import timedelta

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import STORE_TYPES, Category, ImportLog, Product, Sale, Store, store_type_name
from ..security import Principal, require_roles
from ..services.audit import audit, notify
from ..services.importer import import_dataframe, quality_report, read_table
from ..services.integrations import refresh_external_factors
from ..services.settings_store import get_setting

router = APIRouter(prefix="/api/v1", tags=["Данные"])

ANALYST = ("analyst",)
VIEWERS = ("analyst", "manager", "executive")


class ErpImportIn(BaseModel):
    data_type: str
    rows: list[dict]


def _log(db, principal, data_type, source, res=None, error=None):
    db.add(ImportLog(data_type=data_type or "?", source=source, rows_total=res.rows_total if res else 0,
                     rows_loaded=res.rows_loaded if res else 0, rows_rejected=res.rows_rejected if res else 0,
                     status="error" if error else "ok",
                     message=error or "; ".join(res.warnings[:20]), user_id=principal.id))
    db.commit()


@router.post("/data/import", summary="Загрузка данных (файл CSV/XLSX)")
async def import_file(file: UploadFile = File(...), data_type: str | None = Form(default=None),
                      principal: Principal = Depends(require_roles(*ANALYST, allow_api_key=True)),
                      db: Session = Depends(get_db)):
    content = await file.read()
    try:
        df = read_table(content, file.filename or "upload.csv")
        res = import_dataframe(db, df, data_type or None)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        _log(db, principal, data_type, file.filename, error=str(exc))
        raise HTTPException(400, f"Ошибка импорта: {exc}")
    _log(db, principal, res.data_type, file.filename, res)
    audit(db, principal, "data.import", f"{file.filename}: {res.rows_loaded} строк ({res.data_type})")
    notify(db, f"Импорт {file.filename}: загружено {res.rows_loaded} из {res.rows_total} строк",
           role_code="analyst")
    return res.as_dict()


@router.post("/data/import/erp", summary="Загрузка данных из ERP (JSON)")
def import_erp(body: ErpImportIn, principal: Principal = Depends(require_roles(*ANALYST, allow_api_key=True)),
               db: Session = Depends(get_db)):
    try:
        from ..services.importer import normalize_columns
        res = import_dataframe(db, normalize_columns(pd.DataFrame(body.rows)), body.data_type)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        _log(db, principal, body.data_type, "ERP API", error=str(exc))
        raise HTTPException(400, f"Ошибка импорта: {exc}")
    _log(db, principal, res.data_type, "ERP API", res)
    audit(db, principal, "data.import_erp", f"{res.rows_loaded} строк ({res.data_type})")
    return res.as_dict()


@router.get("/data/imports", summary="Журнал загрузок")
def import_log(principal: Principal = Depends(require_roles(*ANALYST)), db: Session = Depends(get_db)):
    rows = db.scalars(select(ImportLog).order_by(ImportLog.created_at.desc()).limit(100))
    return [{"id": r.id, "data_type": r.data_type, "source": r.source, "rows_total": r.rows_total,
             "rows_loaded": r.rows_loaded, "rows_rejected": r.rows_rejected, "status": r.status,
             "message": r.message, "created_at": r.created_at} for r in rows]


@router.get("/data/quality", summary="Контроль качества данных: пропуски, выбросы, дубликаты")
def quality(principal: Principal = Depends(require_roles(*ANALYST)), db: Session = Depends(get_db)):
    return quality_report(db)


@router.post("/data/external/refresh", summary="Загрузка внешних факторов (праздники, погода)")
def refresh_external(weather: bool = False,
                     principal: Principal = Depends(require_roles(*ANALYST, allow_api_key=True)),
                     db: Session = Depends(get_db)):
    res = refresh_external_factors(db, fetch_weather=weather)
    audit(db, principal, "data.external_refresh", str(res))
    return res


@router.get("/data/stats", summary="Сводка по загруженным данным")
def stats(principal: Principal = Depends(require_roles(*VIEWERS)), db: Session = Depends(get_db)):
    dmin, dmax, n = db.execute(select(func.min(Sale.sale_date), func.max(Sale.sale_date), func.count(Sale.id))).one()
    return {"sales_rows": n, "date_from": dmin, "date_to": dmax,
            "products": db.scalar(select(func.count(Product.id))), "stores": db.scalar(select(func.count(Store.id))),
            "dataset": get_setting(db, "dataset")}


@router.get("/data/sales", summary="История продаж ряда (для графика)")
def sales_history(product_id: int | None = None, store_id: int | None = None, category_id: int | None = None,
                  days: int = 180, principal: Principal = Depends(require_roles(*VIEWERS)),
                  db: Session = Depends(get_db)):
    dmax = db.scalar(select(func.max(Sale.sale_date)))
    if not dmax:
        return {"dates": [], "quantity": []}
    q = (select(Sale.sale_date, func.sum(Sale.quantity), func.sum(Sale.revenue))
         .where(Sale.sale_date > dmax - timedelta(days=days)).group_by(Sale.sale_date).order_by(Sale.sale_date))
    if product_id:
        q = q.where(Sale.product_id == product_id)
    if store_id:
        q = q.where(Sale.store_id == store_id)
    if category_id:
        q = q.where(Sale.product_id.in_(select(Product.id).where(Product.category_id == category_id)))
    rows = db.execute(q).all()
    return {"dates": [r[0].isoformat() for r in rows], "quantity": [round(r[1], 2) for r in rows],
            "revenue": [round(r[2], 2) for r in rows]}


# ---------------------------------------------------------------- справочники
@router.get("/products", tags=["Справочники"], summary="Список товаров с фильтрацией")
def products(q: str | None = None, category_id: int | None = None, store_type: str | None = None,
             principal: Principal = Depends(require_roles("analyst", "manager", "executive", allow_api_key=True)),
             db: Session = Depends(get_db)):
    stmt = select(Product).order_by(Product.sku)
    if q:
        stmt = stmt.where(Product.sku.ilike(f"%{q}%") | Product.name.ilike(f"%{q}%"))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if store_type:
        stmt = stmt.where(Product.id.in_(select(Sale.product_id).join(Store, Store.id == Sale.store_id)
                                         .where(Store.store_type == store_type)))
    return [{"id": p.id, "sku": p.sku, "name": p.name, "category_id": p.category_id,
             "category": p.category.name if p.category else None, "unit": p.unit, "price": p.price,
             "shelf_life": p.shelf_life, "lead_time_days": p.lead_time_days, "pack_size": p.pack_size}
            for p in db.scalars(stmt)]


@router.get("/stores", tags=["Справочники"])
def stores(principal: Principal = Depends(require_roles("analyst", "manager", "executive", allow_api_key=True)),
           db: Session = Depends(get_db)):
    return [{"id": s.id, "code": s.code, "name": s.name, "city": s.city, "region": s.region,
             "store_type": s.store_type, "store_type_name": store_type_name(s.store_type)}
            for s in db.scalars(select(Store).order_by(Store.store_type, Store.name))]


@router.get("/store-types", tags=["Справочники"], summary="Типы магазинов")
def store_types(principal: Principal = Depends(require_roles("analyst", "manager", "executive", allow_api_key=True)),
                db: Session = Depends(get_db)):
    used = set(db.scalars(select(Store.store_type).distinct()))
    return [{"code": k, "name": v} for k, v in STORE_TYPES.items() if k in used] + \
        [{"code": k, "name": store_type_name(k)} for k in sorted(used - set(STORE_TYPES)) if k]


@router.get("/categories", tags=["Справочники"], summary="Категории (store_type – только продаваемые в магазинах этого типа)")
def categories(store_type: str | None = None,
               principal: Principal = Depends(require_roles("analyst", "manager", "executive", allow_api_key=True)),
               db: Session = Depends(get_db)):
    # тип магазинов, в которых продаётся категория – по фактическим продажам
    rows = db.execute(select(Product.category_id, Store.store_type).join(Sale, Sale.product_id == Product.id)
                      .join(Store, Store.id == Sale.store_id).distinct()).all()
    types: dict = {}
    for cid, st in rows:
        types.setdefault(cid, set()).add(st)
    out = []
    for c in db.scalars(select(Category).order_by(Category.name)):
        st = sorted(types.get(c.id, set()))
        if store_type and store_type not in st:
            continue
        out.append({"id": c.id, "name": c.name, "parent_id": c.parent_id, "store_types": st})
    return out
