import numpy as np

from app.db import SessionLocal
from app.ml.base import metrics, seasonal_naive, weekday_profile
from app.ml.dataset import load_series
from app.ml.registry import make_forecaster


def test_metrics():
    m = metrics(np.array([10, 20, 0]), np.array([12, 18, 1]))
    assert round(m["mae"], 3) == round(5 / 3, 3)
    assert round(m["mape"], 1) == 15.0  # нулевой факт исключается из MAPE
    m2 = metrics(np.array([10, 0]), np.array([10, 50]), mask=np.array([False, True]))
    assert m2["mae"] == 0


def test_seasonal_naive():
    y = np.tile(np.arange(7, dtype=float), 8)[None, :]
    assert np.allclose(seasonal_naive(y, 7)[0], np.arange(7))


def _quick(algo, params, client):
    db = SessionLocal()
    data = load_series(db, store_id=1, product_ids=[1, 2])
    end = data.Y.shape[1] - 14
    model = make_forecaster(algo, params, {"lags": [7, 14], "rolling_windows": [7]})
    model.fit(data, end)
    pred = model.predict(data, end, 14)
    assert pred.shape == (2, 14) and (pred >= 0).all()
    m = metrics(data.Y[:, end:], pred, data.censored[:, end:])
    assert m["wape"] < 60
    db.close()


def test_lstm_quick(client):
    _quick("lstm", {"epochs": 4, "max_samples": 3000, "hidden_size": 16, "batch_size": 64}, client)


def test_prophet_quick(client):
    _quick("prophet", {}, client)


def test_weekday_profile_alignment():
    week = np.array([1, 2, 3, 4, 5, 6, 7], float)
    y = np.tile(week, 30)[None, :]
    prof = weekday_profile(y, np.zeros_like(y, bool), 205, weeks=26)
    # день t = 205 приходится на 205 % 7 = 2-й элемент недели
    assert np.argmax(prof[0]) == (6 - 205) % 7 and np.argmin(prof[0]) == (0 - 205) % 7


def test_forecasts_differ_between_series(client):
    """Прогнозы разных товаров не должны повторять друг друга с точностью до масштаба."""
    from sqlalchemy import select

    from app.ml.registry import load_artifact
    from app.models import MLModel
    db = SessionLocal()
    data = load_series(db, store_id=1)
    model = load_artifact(db.scalar(select(MLModel).where(MLModel.is_active)))["model"]
    c = np.corrcoef(model.predict(data, None, 28))
    db.close()
    assert c[np.triu_indices(len(c), 1)].mean() < 0.5


def test_refresh_old_demo_only_when_untouched(client):
    from sqlalchemy import func, select

    from app import seed
    from app.config import settings
    from app.models import Sale
    db = SessionLocal()
    rows = db.scalar(select(func.count(Sale.id)))
    assert seed.refresh_old_demo(db) is False
    assert db.scalar(select(func.count(Sale.id))) == rows
    assert not list(settings.backup_dir.glob("demandai_before_*"))
    db.close()
