"""Градиентный бустинг LightGBM: глобальная модель по всем рядам с лаговыми признаками,
прогноз строится рекурсивно на заданный горизонт."""
from __future__ import annotations

import os

import lightgbm as lgb
import numpy as np

from .base import Forecaster, future_frame, weekday_profile
from .dataset import SeriesData


class LightGBMForecaster(Forecaster):
    algorithm = "LightGBM"
    default_params = {"objective": "tweedie", "num_leaves": 15, "learning_rate": 0.03, "n_estimators": 300,
                      "min_data_in_leaf": 200, "feature_fraction": 0.7, "bagging_fraction": 0.9,
                      "bagging_freq": 1, "lambda_l2": 1.0, "max_history_days": 730, "clip_quantile": 0.99}

    def __init__(self, params=None, features=None):
        super().__init__(params, features)
        self.feature_set = 2
        self.booster: lgb.Booster | None = None
        self.feature_names: list[str] = []

    @property
    def lags(self) -> list[int]:
        return sorted({int(x) for x in self.features.get("lags", [7, 14, 21, 28]) if int(x) > 0}) or [7]

    @property
    def windows(self) -> list[int]:
        return sorted({int(x) for x in self.features.get("rolling_windows", [7, 28]) if int(x) > 1})

    def _row_features(self, Yfull, t, ex, level, data: SeriesData, week=None, end: int = 0) -> np.ndarray:
        S = Yfull.shape[0]
        cols, names = [], []
        for lag in self.lags:
            cols.append(Yfull[:, t - lag] / level); names.append(f"lag_{lag}")
        for w in self.windows:
            cols.append(Yfull[:, t - w:t].mean(axis=1) / level); names.append(f"rmean_{w}")
            if w >= 7:
                cols.append(Yfull[:, t - w:t].std(axis=1) / level); names.append(f"rstd_{w}")
        if self.features.get("calendar", True):
            keys = ["dow", "month", "doy_sin", "doy_cos", "weekend"]
            if getattr(self, "feature_set", 1) >= 2:  # у моделей, обученных до версии 3.1, этого признака нет
                keys.append("dom")
            for k in keys:
                cols.append(np.full(S, ex["cal"][k][t])); names.append(k)
        if week is not None:  # обычный уровень этого дня недели именно для этого ряда
            cols.append(week[:, (t - end) % 7]); names.append("weekday_profile")
        cols.append(np.full(S, ex["cal"]["trend"][t])); names.append("trend")
        cols.append(ex["holiday"][:, t]); names.append("holiday")
        # предпраздничный день – обычно пик продаж
        nxt = ex["holiday"][:, t + 1] if t + 1 < ex["holiday"].shape[1] else np.zeros(S)
        cols.append(nxt); names.append("pre_holiday")
        cols.append(ex["promo"][:, t]); names.append("promo")
        cols.append(ex["price"][:, t]); names.append("price_ratio")
        cols.append(ex["temperature"][:, t]); names.append("temperature")
        cols.append(np.log1p(level)); names.append("log_level")
        cols.append(np.array([k[0] for k in data.keys], float)); names.append("product_id")
        cols.append(np.array([k[1] for k in data.keys], float)); names.append("store_id")
        cols.append(data.category.astype(float)); names.append("category_id")
        self.feature_names = names
        return np.column_stack(cols)

    @property
    def _min_t(self) -> int:
        return max(self.lags + self.windows)

    def fit(self, data: SeriesData, end: int) -> None:
        data = self.clean(data, end)
        ex = future_frame(data, end + 1, self.features)
        level = data.level(end)
        Y = data.Y[:, :end]
        week = weekday_profile(data.Y, data.censored, end)
        t0 = max(self._min_t, end - int(self.params["max_history_days"]))
        Xs, ys = [], []
        for t in range(t0, end):
            keep = ~data.censored[:, t]  # дни дефицита не используются как целевые значения
            Xs.append(self._row_features(Y, t, ex, level, data, week, end)[keep])
            ys.append((Y[:, t] / level)[keep])
        X, y = np.vstack(Xs), np.concatenate(ys)
        p = {k: v for k, v in self.params.items() if k not in {"n_estimators", "max_history_days"}}
        p.setdefault("objective", "regression")
        p.update(verbosity=-1, seed=42, num_threads=max(1, (os.cpu_count() or 2) // 2))
        ds = lgb.Dataset(X, y, feature_name=self.feature_names,
                         categorical_feature=["product_id", "store_id", "category_id"], free_raw_data=True)
        self.booster = lgb.train(p, ds, num_boost_round=int(self.params["n_estimators"]))

    def _predict_point(self, data: SeriesData, start: int, horizon: int) -> np.ndarray:
        S = data.n_series
        ex = future_frame(data, start + horizon + 1, self.features)
        level = data.level(start)
        Yfull = np.zeros((S, start + horizon))
        Yfull[:, :start] = data.Y[:, :start]
        week = weekday_profile(data.Y, data.censored, start) if getattr(self, "feature_set", 1) >= 2 else None
        for t in range(start, start + horizon):
            X = self._row_features(Yfull, t, ex, level, data, week, start)
            Yfull[:, t] = np.clip(self.booster.predict(X) * level, 0, None)
        return Yfull[:, start:]

    def feature_importance(self) -> dict[str, float]:
        if not self.booster:
            return {}
        imp = self.booster.feature_importance("gain")
        tot = imp.sum() or 1
        return {n: round(float(v / tot * 100), 2) for n, v in sorted(zip(self.feature_names, imp),
                                                                       key=lambda x: -x[1])}
