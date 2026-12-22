"""Реестр моделей и обучение (FR-05, FR-10): оценка на отложенной выборке, сохранение версии."""
from __future__ import annotations

import logging
import pickle
import threading
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..models import MLModel, Store, TrainingJob
from ..sectors import current_sector, sector_name, use_sector
from ..services.audit import audit, notify
from ..services.settings_store import get_setting
from .base import Forecaster, metrics, seasonal_naive, weekly_wape
from .dataset import load_series
from .ensemble import EnsembleForecaster
from .lgbm import LightGBMForecaster
from .lstm import LSTMForecaster
from .prophet_model import ProphetForecaster

log = logging.getLogger("demandai")

ALGORITHMS: dict[str, type[Forecaster]] = {
    "ensemble": EnsembleForecaster,
    "lightgbm": LightGBMForecaster,
    "prophet": ProphetForecaster,
    "lstm": LSTMForecaster,
}
_train_lock = threading.Lock()


def make_forecaster(algorithm: str, params: dict | None, features: dict | None) -> Forecaster:
    algo = algorithm.lower()
    if algo not in ALGORITHMS:
        raise ValueError(f"Неизвестный алгоритм: {algorithm}. Доступны: {', '.join(ALGORITHMS)}")
    return ALGORITHMS[algo](params, features)


def weekly_forecast(model: Forecaster, data, end: int, days: int) -> np.ndarray:
    """Прогноз на 7 дней вперёд, который обновляется каждую неделю, как в обычной работе.

    Модель не переобучается: каждую неделю она лишь видит продажи прошедших дней."""
    return np.concatenate([model.predict(data, end + d, min(7, days - d)) for d in range(0, days, 7)], axis=1)


def _round(d: dict) -> dict:
    return {k: (round(float(v), 2) if v is not None else None) for k, v in d.items()}


def train_model(db: Session, algorithm: str, params: dict | None = None, test_days: int = 28,
                activate_if_better: bool = False) -> MLModel:
    """Обучает модель, оценивает её на последних test_days днях и регистрирует версию."""
    features = get_setting(db, "features")
    data = load_series(db)
    T = data.Y.shape[1]
    if T < 365 + test_days:
        log.warning("История %s дн. – меньше рекомендуемых 12 месяцев", T)
    if T < 90:
        raise ValueError("Слишком короткая история продаж для обучения (нужно минимум 90 дней, рекомендуется 12 мес.)")
    model = make_forecaster(algorithm, params, features)
    model.test_len = test_days
    end = T - test_days
    t0 = time.time()
    model.fit(data, end)
    pred = model.predict(data, end, test_days)
    pred7 = weekly_forecast(model, data, end, test_days)
    actual = data.Y[:, end:]
    # дни дефицита (остаток 0) исключаются из оценки: фактический спрос в эти дни неизвестен
    mask = data.censored[:, end:]
    regular = regular_series(data, end)
    m = metrics(actual, pred, mask)  # RMSE, MAE, WAPE – по всем рядам
    # MAPE по ТЗ (п. 4.3) – только для товаров с регулярными продажами; для редкого спроса – MAE
    if regular.any():
        m["mape"] = metrics(actual[regular], pred[regular], mask[regular])["mape"]
    # точка отсчёта: наивный прогноз «среднее по этому дню недели за 4 недели»
    naive = np.clip(seasonal_naive(data.Y[:, :end], test_days), 0, None)
    base = metrics(actual, naive, mask)
    base["mape"] = metrics(actual[regular], naive[regular], mask[regular])["mape"] if regular.any() else None
    base["wape_week"] = weekly_wape(actual, naive, mask)
    naive7 = np.concatenate([np.clip(seasonal_naive(data.Y[:, :end + d], 7), 0, None)
                             for d in range(0, test_days, 7)], axis=1)[:, :test_days]
    base["wape_7d"] = weekly_wape(actual, naive7, mask)
    # те же ошибки по сумме всех товаров: отклонения отдельных товаров частично гасят друг друга
    known = ~mask
    base["wape_total"] = weekly_wape(np.where(known, actual, 0).sum(0, keepdims=True),
                                     np.where(known, naive7, 0).sum(0, keepdims=True))
    total = weekly_wape(np.where(known, actual, 0).sum(0, keepdims=True),
                        np.where(known, pred7, 0).sum(0, keepdims=True))
    baseline = _round(base)
    model.calibrate(data, actual, pred, mask)
    per_series = [{"product_id": k[0], "store_id": k[1], "regular": bool(regular[i]),
                   **metrics(actual[i], pred[i], mask[i])} for i, k in enumerate(data.keys)]
    backtest = {"start": data.dates[end].date().isoformat(), "keys": data.keys,
                "actual": actual.round(3).tolist(), "pred": pred.round(3).tolist(), "pred7": pred7.round(3).tolist(),
                "mask": mask.tolist()}
    # разбивка метрик по типам магазинов (продукты / техника / одежда)
    stype = {s.id: s.store_type for s in db.scalars(select(Store))}
    types = np.array([stype.get(k[1], "") for k in data.keys])
    by_type = {}
    for t in sorted(set(types)):
        sel = types == t
        mt = metrics(actual[sel], pred[sel], mask[sel])
        rs = sel & regular
        mt["mape"] = metrics(actual[rs], pred[rs], mask[rs])["mape"] if rs.any() else None
        mt["wape_week"] = weekly_wape(actual[sel], pred[sel], mask[sel])
        mt["wape_7d"] = weekly_wape(actual[sel], pred7[sel], mask[sel])
        by_type[str(t)] = _round(mt)
    if model.refit_on_full:
        model.fit(data, T)
    train_sec = time.time() - t0

    last = db.scalar(select(func.count()).select_from(MLModel).where(MLModel.algorithm == model.algorithm))
    version = f"1.{(last or 0) + 1}"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = settings.artifact_dir / f"{current_sector()}_{algorithm.lower()}_v{version}_{stamp}.pkl"
    extra = {"per_series": per_series, "backtest": backtest, "by_store_type": by_type, "baseline": baseline,
             "regular_series": int(regular.sum()),
             "rare_series": int((~regular).sum()), "train_seconds": round(train_sec, 1),
             "trained_until": data.last_date.date().isoformat()}
    if hasattr(model, "feature_importance"):
        extra["feature_importance"] = model.feature_importance()
    with open(path, "wb") as fh:
        pickle.dump({"model": model, "extra": extra}, fh)

    week, week7 = weekly_wape(actual, pred, mask), weekly_wape(actual, pred7, mask)
    rec = MLModel(name=f"{model.algorithm} v{version}", algorithm=model.algorithm, version=version,
                  hyperparams=model.params, features=features, mape=round(m["mape"], 3),
                  rmse=round(m["rmse"], 3), mae=round(m["mae"], 3), wape=round(m["wape"], 3),
                  wape_week=round(week, 3) if week is not None else None,
                  wape_7d=round(week7, 3) if week7 is not None else None,
                  wape_total=round(total, 3) if total is not None else None,
                  dataset_ref=data.dataset_ref, artifact_uri=path.name)
    db.add(rec)
    db.commit()
    active = db.scalar(select(MLModel).where(MLModel.is_active))
    if active is None or (activate_if_better and is_better(rec, active)):
        activate_model(db, rec.id)
    return rec


def is_better(new: MLModel, old: MLModel) -> bool:
    """Сравнение по ошибке на неделю вперёд; у моделей до версии 6.0 её нет, тогда – по дневной WAPE.

    MAPE не подходит: она завышает ошибку в днях с 1–2 продажами и выгодна моделям, занижающим спрос."""
    if new.wape_7d is not None and old.wape_7d is not None:
        return new.wape_7d < old.wape_7d
    return (new.wape or 1e9) < (old.wape or 1e9)


def regular_series(data, end: int, min_mean: float = 5.0, max_zero_share: float = 0.3) -> np.ndarray:
    """Ряд считается регулярным, если за последний год в среднем продаётся ≥ 5 ед./день
    и дней без продаж (кроме дней дефицита) не больше 30 %."""
    Y = data.Y[:, max(0, end - 365):end]
    ok = ~data.censored[:, max(0, end - 365):end]
    n = np.maximum(ok.sum(axis=1), 1)
    mean = np.where(ok, Y, 0).sum(axis=1) / n
    zero = np.where(ok, Y == 0, False).sum(axis=1) / n
    return (mean >= min_mean) & (zero <= max_zero_share)


def activate_model(db: Session, model_id: int) -> MLModel:
    rec = db.get(MLModel, model_id)
    if not rec:
        raise ValueError("Модель не найдена")
    for m in db.scalars(select(MLModel).where(MLModel.is_active)):
        m.is_active = False
    rec.is_active = True
    db.commit()
    return rec


_cache: dict[str, dict] = {}


def load_artifact(rec: MLModel) -> dict:
    if rec.artifact_uri not in _cache:
        # хранится только имя файла, чтобы папку data можно было переносить между компьютерами
        p = Path(rec.artifact_uri)
        if not p.is_absolute() or not p.exists():
            p = settings.artifact_dir / p.name
        if not p.exists():
            raise FileNotFoundError(f"Файл модели не найден: {p}")
        with open(p, "rb") as fh:
            _cache[rec.artifact_uri] = pickle.load(fh)
    return _cache[rec.artifact_uri]


def run_training_job(job_id: int, activate_if_better: bool = False, sector: str | None = None) -> None:
    """Выполняется в фоновом потоке. Задания выполняются последовательно."""
    with use_sector(sector or current_sector()):
        _run_training_job(job_id, activate_if_better)


def _run_training_job(job_id: int, activate_if_better: bool) -> None:
    db = SessionLocal()
    try:
        job = db.get(TrainingJob, job_id)
        with _train_lock:
            job.status, job.started_at = "running", datetime.now()
            db.commit()
            try:
                rec = train_model(db, job.algorithm, job.hyperparams or {},
                                  activate_if_better=activate_if_better)
                job.status, job.model_id = "done", rec.id
                num = lambda v: f"{v:.1f}".replace(".", ",")
                job.message = (f"ошибка на неделю вперёд {num(rec.wape_7d if rec.wape_7d is not None else rec.wape)} %, "
                               f"по дням {num(rec.wape)} %")
                notify(db, f"{sector_name()}: обучение {rec.name} завершено, {job.message}", role_code="analyst")
                audit(db, None, "model.trained", f"{sector_name()}, {rec.name}: {job.message}, "
                                                 f"MAPE {rec.mape:.2f}%, RMSE {rec.rmse:.2f}, MAE {rec.mae:.2f}")
            except Exception as exc:  # noqa: BLE001
                log.exception("Ошибка обучения")
                job.status, job.message = "error", str(exc)
                notify(db, f"{sector_name()}: ошибка обучения {job.algorithm}: {exc}", role_code="analyst")
                audit(db, None, "model.train_failed", str(exc), level="error")
            job.finished_at = datetime.now()
            db.commit()
    finally:
        db.close()


def start_training(db: Session, algorithm: str, params: dict | None, trigger: str, user_id: int | None,
                   activate_if_better: bool = False, background: bool = True) -> TrainingJob:
    algorithm = algorithm.lower()
    if algorithm not in ALGORITHMS:
        raise ValueError(f"Неизвестный алгоритм: {algorithm}")
    job = TrainingJob(algorithm=algorithm, hyperparams=params or {}, trigger=trigger, user_id=user_id)
    db.add(job)
    db.commit()
    if background:
        threading.Thread(target=run_training_job, args=(job.id, activate_if_better, current_sector()), daemon=True).start()
    else:
        run_training_job(job.id, activate_if_better)
        db.refresh(job)
    return job


def _no_nan(v):
    """NaN → None: у ряда без продаж за проверочный период MAPE не определён, а в JSON нет значения NaN."""
    if isinstance(v, dict):
        return {k: _no_nan(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_no_nan(x) for x in v]
    return None if isinstance(v, float) and v != v else v


def model_details(rec: MLModel) -> dict:
    art = load_artifact(rec)
    extra = art["extra"]
    return _no_nan({k: extra.get(k) for k in ("per_series", "train_seconds", "trained_until", "feature_importance",
                                      "regular_series", "rare_series", "by_store_type", "baseline")})


def backtest_series(rec: MLModel, product_id: int, store_id: int | None) -> dict | None:
    """Прогноз модели на отложенном периоде против факта – для сравнения план/факт."""
    bt = load_artifact(rec)["extra"]["backtest"]
    keys = [tuple(k) for k in bt["keys"]]
    idx = [i for i, k in enumerate(keys) if k[0] == product_id and (store_id is None or k[1] == store_id)]
    if not idx:
        return None
    a = np.array(bt["actual"])[idx].sum(axis=0)
    p = np.array(bt.get("pred7") or bt["pred"])[idx].sum(axis=0)     # как в работе: прогноз на неделю вперёд
    mask = np.array(bt.get("mask", np.zeros((len(keys), len(a)), bool)))[idx].any(axis=0)
    return {"start": bt["start"], "actual": a.round(2).tolist(), "pred": p.round(2).tolist(),
            "stockout": mask.tolist(), **_no_nan(metrics(a, p, mask))}
