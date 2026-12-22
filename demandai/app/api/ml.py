from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..ml.registry import ALGORITHMS, activate_model, model_details, start_training
from ..models import MLModel, TrainingJob
from ..security import Principal, require_roles
from ..services.audit import audit
from ..services.integrations import reschedule, scheduler_status
from ..services.reports import model_error
from ..services.settings_store import get_setting, set_setting

router = APIRouter(prefix="/api/v1/models", tags=["ML-модели"])


class TrainIn(BaseModel):
    algorithm: str = "ensemble"
    hyperparams: dict | None = None
    activate_if_better: bool = False


class FeaturesIn(BaseModel):
    lags: list[int]
    rolling_windows: list[int]
    calendar: bool = True
    holidays: bool = True
    promo: bool = True
    price: bool = True
    weather: bool = True


class ScheduleIn(BaseModel):
    enabled: bool = True
    day_of_week: str = "sun"
    hour: int = 2
    minute: int = 0
    algorithms: list[str] = ["ensemble"]


class ReplenishmentIn(BaseModel):
    service_level: float = 0.95
    default_lead_time: int = 2


def _model_out(m: MLModel) -> dict:
    return {"id": m.id, "name": m.name, "algorithm": m.algorithm, "version": m.version,
            "hyperparams": m.hyperparams, "features": m.features, "mape": m.mape, "rmse": m.rmse, "mae": m.mae,
            "wape": m.wape, "wape_week": m.wape_week, "wape_7d": m.wape_7d,
            "wape_total": m.wape_total, "error": model_error(m), "dataset_ref": m.dataset_ref, "is_active": m.is_active, "created_at": m.created_at}


@router.get("", summary="Реестр моделей")
def list_models(principal: Principal = Depends(require_roles("analyst", "manager", "executive")),
                db: Session = Depends(get_db)):
    return [_model_out(m) for m in db.scalars(select(MLModel).order_by(MLModel.created_at.desc()))]


@router.get("/algorithms", summary="Алгоритмы и гиперпараметры по умолчанию")
def algorithms(principal: Principal = Depends(require_roles("analyst"))):
    return {k: {"name": v.algorithm, "defaults": v.default_params} for k, v in ALGORITHMS.items()}


@router.get("/jobs", summary="История задач обучения")
def jobs(principal: Principal = Depends(require_roles("analyst")), db: Session = Depends(get_db)):
    return [{"id": j.id, "algorithm": j.algorithm, "status": j.status, "trigger": j.trigger,
             "model_id": j.model_id, "message": j.message, "started_at": j.started_at,
             "finished_at": j.finished_at, "created_at": j.created_at}
            for j in db.scalars(select(TrainingJob).order_by(TrainingJob.id.desc()).limit(50))]


@router.post("/train", summary="Запуск обучения модели")
def train(body: TrainIn, principal: Principal = Depends(require_roles("analyst", allow_api_key=True)),
          db: Session = Depends(get_db)):
    try:
        job = start_training(db, body.algorithm, body.hyperparams,
                             trigger="api" if principal.api_key else "manual", user_id=principal.id,
                             activate_if_better=body.activate_if_better)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    audit(db, principal, "model.train_started", f"{body.algorithm} {body.hyperparams or ''}")
    return {"job_id": job.id, "status": job.status}


@router.get("/settings/features", summary="Настройка признаков модели")
def get_features(principal: Principal = Depends(require_roles("analyst")), db: Session = Depends(get_db)):
    return get_setting(db, "features")


@router.put("/settings/features")
def put_features(body: FeaturesIn, principal: Principal = Depends(require_roles("analyst")),
                 db: Session = Depends(get_db)):
    if not body.lags or any(x < 1 or x > 365 for x in body.lags):
        raise HTTPException(400, "Лаги должны быть в диапазоне 1..365")
    set_setting(db, "features", body.model_dump())
    audit(db, principal, "settings.features", str(body.model_dump()))
    return body


@router.get("/settings/schedule", summary="Расписание автоматического переобучения")
def get_schedule(principal: Principal = Depends(require_roles("analyst", "admin")), db: Session = Depends(get_db)):
    return {**get_setting(db, "retrain_schedule"), "status": scheduler_status()}


@router.put("/settings/schedule")
def put_schedule(body: ScheduleIn, principal: Principal = Depends(require_roles("analyst", "admin")),
                 db: Session = Depends(get_db)):
    bad = [a for a in body.algorithms if a not in ALGORITHMS]
    if bad:
        raise HTTPException(400, f"Неизвестные алгоритмы: {bad}")
    set_setting(db, "retrain_schedule", body.model_dump())
    reschedule()
    audit(db, principal, "settings.schedule", str(body.model_dump()))
    return body


@router.get("/settings/replenishment", summary="Параметры расчёта заказа")
def get_repl(principal: Principal = Depends(require_roles("analyst", "manager")), db: Session = Depends(get_db)):
    return get_setting(db, "replenishment")


@router.put("/settings/replenishment")
def put_repl(body: ReplenishmentIn, principal: Principal = Depends(require_roles("analyst", "manager")),
             db: Session = Depends(get_db)):
    if not 0.5 <= body.service_level <= 0.999:
        raise HTTPException(400, "Уровень сервиса должен быть в диапазоне 0.5–0.999")
    set_setting(db, "replenishment", body.model_dump())
    audit(db, principal, "settings.replenishment", str(body.model_dump()))
    return body


@router.get("/{model_id}", summary="Карточка модели: метрики по рядам, важность признаков")
def get_model(model_id: int, principal: Principal = Depends(require_roles("analyst", "manager", "executive")),
              db: Session = Depends(get_db)):
    m = db.get(MLModel, model_id)
    if not m:
        raise HTTPException(404, "Модель не найдена")
    try:
        details = model_details(m)
    except FileNotFoundError as exc:
        details = {"error": str(exc)}
    return {**_model_out(m), **details}


@router.patch("/{model_id}/activate", summary="Активация версии модели")
def activate(model_id: int, principal: Principal = Depends(require_roles("analyst")), db: Session = Depends(get_db)):
    try:
        m = activate_model(db, model_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    audit(db, principal, "model.activate", m.name)
    return _model_out(m)
