from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Report
from ..sectors import current_sector
from ..security import Principal, require_roles
from ..services import reports as rep
from ..services.audit import audit

router = APIRouter(prefix="/api/v1/reports", tags=["Отчёты и KPI"])
VIEW = ("manager", "analyst", "executive")

TITLES = {"sales": "Сводный отчёт по продажам", "kpi": "Ключевые показатели (KPI)",
          "recommendations": "Рекомендации по закупкам", "models": "Сравнение ИИ-моделей",
          "forecast": "Прогноз спроса"}


@router.get("/kpi", summary="Дашборд KPI: точность прогнозов, дефицит, оборачиваемость (format – выгрузка файлом)")
def kpi(days: int = 90, store_id: int | None = None, category_id: int | None = None, store_type: str | None = None,
        format: str | None = None,
        principal: Principal = Depends(require_roles(*VIEW)), db: Session = Depends(get_db)):
    if format:
        return report("kpi", format=format, principal=principal, db=db)
    return rep.kpi(db, days, store_id, category_id, store_type)


@router.get("/summary", summary="Сводный отчёт по категориям, магазинам и периодам")
def summary(group_by: str = "category", period: str = "M", date_from: date | None = None,
            date_to: date | None = None, store_id: int | None = None, category_id: int | None = None,
            store_type: str | None = None,
            principal: Principal = Depends(require_roles(*VIEW)), db: Session = Depends(get_db)):
    df = rep.sales_summary(db, date_from, date_to, group_by, period, store_id, category_id, store_type)
    return {"columns": list(df.columns), "rows": df.astype(object).where(df.notna(), None).values.tolist()}


@router.get("/{report_type}", summary="Формирование и выгрузка отчёта (xlsx, pdf, csv)")
def report(report_type: str, format: str = "xlsx", group_by: str = "category", period: str = "M",
           date_from: date | None = None, date_to: date | None = None, request_id: int | None = None,
           store_id: int | None = None, category_id: int | None = None, store_type: str | None = None,
           principal: Principal = Depends(require_roles(*VIEW)), db: Session = Depends(get_db)):
    if report_type == "sales":
        df = rep.sales_summary(db, date_from, date_to, group_by, period, store_id, category_id, store_type)
    elif report_type == "kpi":
        df = rep.kpi_table(db)
    elif report_type == "recommendations":
        df = rep.recommendations_table(db, request_id)
    elif report_type == "models":
        df = rep.models_table(db)
    elif report_type == "forecast":
        if not request_id:
            raise HTTPException(400, "Укажите request_id")
        df = rep.forecast_table(db, request_id)
    else:
        raise HTTPException(404, "Тип отчёта: sales, kpi, recommendations, models, forecast")
    try:
        data, mime = rep.export(df, format, TITLES[report_type])
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    fname = f"{report_type}_{current_sector()}_{datetime.now():%Y%m%d_%H%M%S}.{format}"
    path = settings.export_dir / fname
    path.write_bytes(data)
    db.add(Report(report_type=report_type, file_format=format, file_path=str(path), user_id=principal.id))
    db.commit()
    audit(db, principal, "report.export", fname)
    return Response(data, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{fname}"'})
