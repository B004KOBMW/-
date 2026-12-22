"""Ансамбль: среднее трёх прогнозов, которые ошибаются по-разному.

1. Уровень – экспоненциальное сглаживание продаж, очищенных от дня недели и акций. Быстро замечает рост и спад.
2. Два градиентных бустинга LightGBM, обученных на отношении продаж к недавнему уровню ряда: один помнит уровень
   около четырёх недель и минимизирует среднюю ошибку, второй – около полутора недель и предсказывает среднее.

После первой недели прогноза рост и спад постепенно гасятся (damp_trend): бустинг прогнозирует день за днём по
собственным прогнозам, и недавний всплеск продаж иначе разгонялся бы без предела.

Отличия от обычной модели LightGBM: дни без данных не считаются нулевыми продажами, а заполняются обычными для
этого дня недели; продажи нормируются на недавний уровень, а не на среднее за год; добавлены лаги 1–3 дня."""
from __future__ import annotations

import os
from dataclasses import replace

import lightgbm as lgb
import numpy as np
import pandas as pd

from .base import Forecaster, future_frame, weekday_profile
from .dataset import SeriesData
from .lgbm import LightGBMForecaster

LAGS, WINDOWS = [1, 2, 3, 7, 14, 21, 28], [3, 7, 14, 28, 56]
FAST = 0.3            # сглаживание для признака «уровень последних дней»
MAX_RATIO = 20.0      # защита от выбросов в отношении «продажи / уровень»


def fill_gaps(data: SeriesData, end: int) -> SeriesData:
    """Дни без данных и дни дефицита до end заменяются средним за 4 недели с поправкой на день недели."""
    cens = data.censored[:, :end]
    if not cens.any():
        return data
    Y = data.Y[:, :end]
    prof = np.maximum(weekday_profile(Y, cens, end)[:, (np.arange(end) - end) % 7], 0.05)
    base = pd.DataFrame(np.where(cens, np.nan, Y / prof).T).rolling(28, min_periods=3).mean().ffill().bfill()
    out = data.Y.copy()
    out[:, :end] = np.where(cens, base.fillna(0).to_numpy().T * prof, Y)
    return replace(data, Y=out)


def smooth(Y: np.ndarray, alpha: float) -> np.ndarray:
    """Экспоненциальное среднее: столбец t – уровень по дням до t, не включая сам день t. Форма (S, T + 1)."""
    E = np.empty((Y.shape[0], Y.shape[1] + 1))
    E[:, 0] = Y[:, :14].mean(axis=1)
    for t in range(Y.shape[1]):
        E[:, t + 1] = (1 - alpha) * E[:, t] + alpha * Y[:, t]
    return E


def damp_trend(P: np.ndarray, level: np.ndarray, damping: float, cap: float, start: int = 7) -> np.ndarray:
    """Начиная с дня start отклонение прогноза от устойчивого уровня растёт медленнее и не больше чем в cap раз.

    Отклонение – отношение средних за 7 дней: прогноз ансамбля к прогнозу модели уровня. Рисунок по дням сохраняется."""
    if P.shape[1] <= start:
        return P
    week = lambda x: pd.DataFrame(x.T).rolling(7, min_periods=1).mean().to_numpy().T
    ratio = np.maximum(week(P), 1e-6) / np.maximum(week(level), 1e-6)
    drift = np.log(ratio[:, start:] / ratio[:, start - 1:start])
    out = P.copy()
    out[:, start:] *= np.exp(np.clip(drift * damping, -np.log(cap), np.log(cap)) - drift)
    return out


class LevelModel:
    """Уровень × профиль дней недели × эффект акции. Скорость сглаживания подбирается по последним месяцам истории."""

    MEMORY = 180

    def __init__(self, alphas: list[float], use_promo: bool):
        self.alphas, self.use_promo = alphas, use_promo
        self.alpha = alphas[0]
        self.uplift = np.ones(1)

    def fit(self, data: SeriesData, raw: SeriesData, end: int) -> None:
        lo = max(0, end - 365)
        ok, promo, y = ~data.censored[:, lo:end], data.promo[:, lo:end] > 0, data.Y[:, lo:end]
        self.uplift = np.ones(data.n_series)
        if self.use_promo and (ok & promo).any():
            usual, on = ok & ~promo, ok & promo
            level = np.maximum(np.where(usual, y, 0).sum(1) / np.maximum(usual.sum(1), 1), 0.05)
            sold, days = np.where(on, y, 0).sum(1), on.sum(1)
            common = sold.sum() / max((days * level).sum(), 1e-9)
            # ряд с короткой историей акций тянется к среднему эффекту по всем рядам (вес – 30 дней)
            self.uplift = np.clip((sold + 30 * level * common) / ((days + 30) * level), 0.5, 5.0)
        starts = [end - 28 * k for k in range(1, 5) if end - 28 * k >= 60]
        errors = []
        for a in self.alphas:
            e = 0.0
            for st in starts:
                known = ~raw.censored[:, st:st + 28]
                fact, pred = np.where(known, raw.Y[:, st:st + 28], 0), np.where(known, self.predict(data, st, 28, a), 0)
                diff = (fact - pred).reshape(len(fact), 4, 7).sum(axis=2)
                e += np.abs(diff).sum() / max(fact.sum(), 1e-9)
            errors.append(e)
        self.alpha = self.alphas[int(np.argmin(errors))] if starts else 0.1

    def predict(self, data: SeriesData, start: int, horizon: int, alpha: float | None = None) -> np.ndarray:
        alpha = alpha or self.alpha
        n = min(start, self.MEMORY)
        prof = weekday_profile(data.Y, data.censored, start)
        up = self.uplift if len(self.uplift) == data.n_series else np.ones(data.n_series)
        effect = lambda promo: np.where(promo > 0, up[:, None], 1.0) if self.use_promo else 1.0
        clean = data.Y[:, start - n:start] / np.maximum(prof[:, np.arange(-n, 0) % 7], 0.05) / effect(data.promo[:, start - n:start])
        w = (1 - alpha) ** np.arange(n - 1, -1, -1)
        promo = np.zeros((data.n_series, horizon))           # план акций известен только в пределах загруженных данных
        known = data.promo[:, start:start + horizon]
        promo[:, :known.shape[1]] = known
        return ((clean * w).sum(1) / w.sum())[:, None] * prof[:, np.arange(horizon) % 7] * effect(promo)


class RecentBoost(LightGBMForecaster):
    """LightGBM на отношении продаж к недавнему уровню ряда. Прогноз рекурсивный, по одному дню."""

    def __init__(self, params: dict, features: dict, alpha: float):
        super().__init__(params, {**features, "lags": LAGS, "rolling_windows": WINDOWS})
        self.alpha = alpha

    def _rows(self, Y, t, ex, slow, fast, year, data, week, end) -> tuple[np.ndarray, np.ndarray]:
        level = np.maximum(slow, 0.1)
        X = self._row_features(Y, t, ex, level, data, week, end)
        self.feature_names = [*self.feature_names, "level_fast", "level_to_year"]
        return np.column_stack([X, fast / level, slow / year]), level

    def fit(self, data: SeriesData, end: int) -> None:
        ex = future_frame(data, end + 1, self.features)
        Y, year = data.Y[:, :end], data.level(end)
        week = weekday_profile(data.Y, data.censored, end)
        slow, fast = smooth(Y, self.alpha), smooth(Y, FAST)
        Xs, ys = [], []
        for t in range(max(self._min_t, end - int(self.params["max_history_days"])), end):
            keep = ~data.censored[:, t]
            X, level = self._rows(Y, t, ex, slow[:, t], fast[:, t], year, data, week, end)
            Xs.append(X[keep])
            ys.append((Y[:, t] / level)[keep])
        p = {k: v for k, v in self.params.items() if k not in {"n_estimators", "max_history_days", "clip_quantile"}}
        p.update(verbosity=-1, seed=42, num_threads=max(1, (os.cpu_count() or 2) // 2))
        ds = lgb.Dataset(np.vstack(Xs), np.minimum(np.concatenate(ys), MAX_RATIO), feature_name=self.feature_names,
                         categorical_feature=["product_id", "store_id", "category_id"], free_raw_data=True)
        self.booster = lgb.train(p, ds, num_boost_round=int(self.params["n_estimators"]))

    def _predict_point(self, data: SeriesData, start: int, horizon: int) -> np.ndarray:
        ex = future_frame(data, start + horizon + 1, self.features)
        Y = np.zeros((data.n_series, start + horizon))
        Y[:, :start] = data.Y[:, :start]
        year, week = data.level(start), weekday_profile(data.Y, data.censored, start)
        slow, fast = smooth(Y[:, :start], self.alpha)[:, -1], smooth(Y[:, :start], FAST)[:, -1]
        for t in range(start, start + horizon):
            X, level = self._rows(Y, t, ex, slow, fast, year, data, week, start)
            Y[:, t] = np.clip(self.booster.predict(X) * level, 0, None)
            slow = (1 - self.alpha) * slow + self.alpha * Y[:, t]
            fast = (1 - FAST) * fast + FAST * Y[:, t]
        return Y[:, start:]


class EnsembleForecaster(Forecaster):
    algorithm = "Ансамбль"
    default_params = {"level_alphas": [0.03, 0.06, 0.1, 0.15, 0.25, 0.4], "boost_alphas": [0.08, 0.2],
                      "trend_damping": 0.5, "trend_cap": 1.5,
                      "num_leaves": 15, "learning_rate": 0.03, "n_estimators": 300, "min_data_in_leaf": 200,
                      "feature_fraction": 0.7, "bagging_fraction": 0.9, "bagging_freq": 1, "lambda_l2": 1.0,
                      "max_history_days": 730, "clip_quantile": 0.99}
    OBJECTIVES = ("l1", "tweedie")

    def __init__(self, params: dict | None = None, features: dict | None = None):
        super().__init__(params, features)
        p = {k: v for k, v in self.params.items() if k not in {"level_alphas", "boost_alphas", "trend_damping", "trend_cap"}}
        self.level = LevelModel([float(a) for a in self.params["level_alphas"]], self.features.get("promo", True))
        self.boosts = [RecentBoost({**p, "objective": o}, self.features, float(a))
                       for o, a in zip(self.OBJECTIVES, self.params["boost_alphas"])]
        self.keys: list[tuple[int, int]] = []

    def clean(self, data: SeriesData, end: int) -> SeriesData:
        return super().clean(fill_gaps(data, end), end)

    def fit(self, data: SeriesData, end: int) -> None:
        ready = self.clean(data, end)
        self.keys = list(data.keys)
        self.level.fit(ready, data, end)
        for b in self.boosts:
            b.fit(ready, end)

    def _predict_point(self, data: SeriesData, start: int, horizon: int) -> np.ndarray:
        # прогноз могут попросить для части рядов: эффект акций берётся для них же
        pos = {k: i for i, k in enumerate(self.keys)}
        lvl = LevelModel(self.level.alphas, self.level.use_promo)
        lvl.alpha = self.level.alpha
        lvl.uplift = np.array([self.level.uplift[pos[k]] if k in pos else 1.0 for k in data.keys])
        parts = [np.clip(np.nan_to_num(p), 0, None) for p in
                 (lvl.predict(data, start, horizon), *(b._predict_point(data, start, horizon) for b in self.boosts))]
        return damp_trend(np.mean(parts, axis=0), parts[0], float(self.params["trend_damping"]),
                          float(self.params["trend_cap"]))

    def feature_importance(self) -> dict[str, float]:
        imps = [b.feature_importance() for b in self.boosts if b.booster]
        if not imps:
            return {}
        return dict(sorted(((n, round(float(np.mean([i.get(n, 0) for i in imps])), 2)) for n in imps[0]),
                           key=lambda x: -x[1]))
