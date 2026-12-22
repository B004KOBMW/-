"""Внешние факторы (FR-03), передача заказов в ERP, резервное копирование, плановое переобучение (FR-10)."""
from __future__ import annotations

import json
import logging
import zipfile
from datetime import date, datetime, timedelta

import holidays as holidays_lib
import httpx
import pandas as pd
from sqlalchemy import func, inspect, select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..db import Base, SessionLocal, engine
from ..models import ExternalFactor, Recommendation, Sale, Store
from ..sectors import SECTORS, use_sector
from .settings_store import get_setting

log = logging.getLogger("demandai")

# Координаты крупных городов – для загрузки погоды из Open-Meteo
CITY_COORDS = {
    "Алматы": (43.24, 76.89), "Астана": (51.17, 71.45), "Шымкент": (42.32, 69.59),
    "Караганда": (49.80, 73.10), "Актобе": (50.28, 57.17), "Павлодар": (52.29, 76.97),
    "Москва": (55.75, 37.62), "Санкт-Петербург": (59.94, 30.31),
}


def refresh_external_factors(db: Session, fetch_weather: bool | None = None) -> dict:
    """Заполняет external_factors: праздники (библиотека holidays) и погода (Open-Meteo, без ключа)."""
    dmin, dmax = db.execute(select(func.min(Sale.sale_date), func.max(Sale.sale_date))).one()
    if not dmin:
        return {"holidays": 0, "weather": 0}
    dmax_f = dmax + timedelta(days=120)
    regions = {(s.region or s.city or "default"): (s.city or s.region) for s in db.scalars(select(Store))}
    years = list(range(dmin.year, dmax_f.year + 1))
    country = holidays_lib.country_holidays(
        get_setting(db, "dataset")["country"] or settings.holiday_country, years=years)
    existing = {(f.factor_date, f.region): f for f in db.scalars(select(ExternalFactor))}
    n_h = n_w = 0
    for region in regions:
        for d, _name in country.items():
            if dmin <= d <= dmax_f:
                f = existing.get((d, region))
                if f is None:
                    f = ExternalFactor(factor_date=d, region=region)
                    db.add(f)
                    existing[(d, region)] = f
                f.is_holiday = True
                n_h += 1
    db.commit()
    integ = get_setting(db, "integrations")
    if fetch_weather is None:
        fetch_weather = bool(integ.get("weather_enabled"))
    if fetch_weather:
        for region, city in regions.items():
            coords = CITY_COORDS.get(city or "")
            if not coords:
                continue
            try:
                r = httpx.get("https://archive-api.open-meteo.com/v1/archive", timeout=30, params={
                    "latitude": coords[0], "longitude": coords[1], "start_date": dmin.isoformat(),
                    "end_date": min(dmax, date.today() - timedelta(days=2)).isoformat(),
                    "daily": "temperature_2m_mean,precipitation_sum", "timezone": "auto"})
                r.raise_for_status()
                daily = r.json()["daily"]
            except Exception as exc:  # noqa: BLE001
                log.warning("Open-Meteo недоступен для %s: %s", city, exc)
                continue
            for d, t, p in zip(daily["time"], daily["temperature_2m_mean"], daily["precipitation_sum"]):
                dd = date.fromisoformat(d)
                f = existing.get((dd, region))
                if f is None:
                    f = ExternalFactor(factor_date=dd, region=region, is_holiday=False)
                    db.add(f)
                    existing[(dd, region)] = f
                f.temperature, f.precipitation = t, p
                n_w += 1
        db.commit()
    return {"holidays": n_h, "weather": n_w}


def send_to_erp(db: Session, recs: list[Recommendation]) -> dict:
    """Передача утверждённого заказа в ERP. Если адрес ERP не задан – заказ сохраняется в файл
    (папка data/exports), который можно загрузить в учётную систему вручную."""
    payload = {"created_at": datetime.now().isoformat(timespec="seconds"), "lines": [
        {"sku": r.product.sku, "store": r.store.code, "quantity": r.final_qty,
         "order_date": r.order_date.isoformat(), "recommendation_id": r.id} for r in recs]}
    integ = get_setting(db, "integrations")
    if integ.get("erp_url"):
        headers = {"Authorization": f"Bearer {integ['erp_token']}"} if integ.get("erp_token") else {}
        resp = httpx.post(integ["erp_url"], json=payload, headers=headers, timeout=30)
        resp.raise_for_status()
        target = integ["erp_url"]
    else:
        path = settings.export_dir / f"erp_order_{datetime.now():%Y%m%d_%H%M%S}.json"
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        target = str(path)
    for r in recs:
        r.status = "sent"
    db.commit()
    return {"sent": len(recs), "target": target}


def make_backup() -> str:
    """Резервная копия: все таблицы в CSV внутри ZIP-архива (работает и для SQLite, и для PostgreSQL)."""
    path = settings.backup_dir / f"backup_{datetime.now():%Y%m%d_%H%M%S}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf, engine.connect() as conn:
        for table in Base.metadata.sorted_tables:
            df = pd.read_sql(text(f"SELECT * FROM {table.name}"), conn)
            zf.writestr(f"{table.name}.csv", df.to_csv(index=False))
    return str(path)


def health() -> dict:
    out = {"database": "ok", "tables": len(inspect(engine).get_table_names())}
    try:
        with engine.connect() as c:
            c.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        out["database"] = f"error: {exc}"
    out["scheduler"] = scheduler_status()
    disk = sum(p.stat().st_size for p in settings.artifact_dir.glob("*") if p.is_file())
    out["model_artifacts_mb"] = round(disk / 1e6, 2)
    return out


# ---------------------------------------------------------------- планировщик (FR-10)
_scheduler = None


def _scheduled_retrain():
    from ..ml.registry import start_training
    db = SessionLocal()
    try:
        cfg = get_setting(db, "retrain_schedule")
        if not cfg.get("enabled"):
            return
        for sector in SECTORS:
            with use_sector(sector):
                if not db.scalar(select(Sale.id).limit(1)):
                    continue
                for algo in cfg.get("algorithms", ["ensemble"]):
                    start_training(db, algo, None, trigger="schedule", user_id=None, activate_if_better=True,
                                   background=False)
    finally:
        db.close()


def _scheduled_backup():
    try:
        make_backup()
    except Exception as exc:  # noqa: BLE001
        log.warning("Резервное копирование не выполнено: %s", exc)


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        return
    from apscheduler.schedulers.background import BackgroundScheduler
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.start()
    reschedule()
    _scheduler.add_job(_scheduled_backup, "cron", hour=1, minute=0, id="daily_backup", replace_existing=True)


def reschedule() -> None:
    if _scheduler is None:
        return
    db = SessionLocal()
    try:
        cfg = get_setting(db, "retrain_schedule")
    finally:
        db.close()
    _scheduler.add_job(_scheduled_retrain, "cron", day_of_week=cfg.get("day_of_week", "sun"),
                       hour=int(cfg.get("hour", 2)), minute=int(cfg.get("minute", 0)),
                       id="weekly_retrain", replace_existing=True)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def scheduler_status() -> dict:
    if _scheduler is None:
        return {"running": False}
    jobs = {j.id: (j.next_run_time.isoformat() if j.next_run_time else None) for j in _scheduler.get_jobs()}
    return {"running": True, "next_runs": jobs}
