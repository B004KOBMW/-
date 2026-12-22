import numpy as np
import pandas as pd

from app.db import SessionLocal
from app.ml.base import metrics, seasonal_naive, spread, weekday_profile
from app.ml.dataset import SeriesData, load_series
from app.ml.ensemble import EnsembleForecaster, fill_gaps
from app.ml.registry import make_forecaster

FEATURES = {"lags": [7, 14], "rolling_windows": [7], "calendar": True, "holidays": True, "promo": True, "price": True,
            "weather": True}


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


def _toy_series(days: int = 200, growth: float = 0.0) -> SeriesData:
    """Три ряда с недельным профилем; последние 14 дней продажи растут на growth в день. Один ряд с пропуском."""
    rng = np.random.default_rng(0)
    week = np.array([1, .9, .9, 1, 1.2, 1.5, .8])
    t = np.arange(days)
    trend = np.where(t >= days - 14, (1 + growth) ** (t - days + 14), 1.0)
    Y = np.stack([rng.poisson(m * week[t % 7] * trend) for m in (10, 25, 60)]).astype(float)
    censored = np.zeros_like(Y, bool)
    censored[1, 100:110], Y[1, 100:110] = True, 0
    return SeriesData([(i, 1) for i in range(3)], pd.date_range("2020-01-01", periods=days), Y, np.zeros_like(Y),
                      np.ones_like(Y), np.zeros(3), censored, np.ones(3, int), ["x"] * 3,
                      pd.DataFrame(columns=["date", "region", "temperature", "is_holiday"]), "toy", "KZ")


def test_ensemble_growth_is_limited():
    """Недавний всплеск не разгоняет прогноз без предела: за 90 дней не больше чем в 1,5 раза от первой недели."""
    data = _toy_series(growth=0.06)
    m = EnsembleForecaster({"n_estimators": 60, "min_data_in_leaf": 20}, FEATURES)
    m.fit(data, 200)
    P = m.predict(data, 200, 90)
    first, last = P[:, :7].mean(axis=1), P[:, -7:].mean(axis=1)
    assert (first > data.Y[:, 100:180].mean(axis=1)).all()          # рост замечен
    assert (last < 1.6 * first).all()
    assert np.allclose(P[:, :7], m.predict(data, 200, 7))           # на неделю вперёд ограничение не действует


def test_ensemble_fills_gaps_instead_of_zero_sales():
    data = _toy_series()
    filled = fill_gaps(data, 200)
    assert data.Y[1, 100:110].sum() == 0 and 15 < filled.Y[1, 100:110].mean() < 35
    assert np.array_equal(filled.Y[0], data.Y[0])


def test_spread_between_independent_and_linked_errors():
    d = np.array([3.0, 4.0])
    assert spread((d ** 2).sum(), d.sum(), 0) == 5 and spread((d ** 2).sum(), d.sum(), 1) == 7
    assert 5 < spread((d ** 2).sum(), d.sum(), 0.5) < 7
