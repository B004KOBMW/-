"""Аддитивная модель временных рядов Prophet: отдельная модель для каждого ряда «товар × магазин»."""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from .base import Forecaster, future_frame, seasonal_naive
from .dataset import SeriesData

logging.getLogger("prophet.plot").disabled = True  # предупреждение об отсутствии plotly не нужно
for _name in ("prophet", "cmdstanpy"):
    logging.getLogger(_name).setLevel(logging.ERROR)


class ProphetForecaster(Forecaster):
    algorithm = "Prophet"
    default_params = {"changepoint_prior_scale": 0.05, "seasonality_prior_scale": 10.0,
                      "seasonality_mode": "multiplicative", "max_history_days": 730,
                      "clip_quantile": 0.99}

    def __init__(self, params=None, features=None):
        super().__init__(params, features)
        self.models: dict[tuple[int, int], str] = {}  # сериализованные модели (JSON)

    def _regressors(self) -> list[str]:
        regs = []
        if self.features.get("promo", True):
            regs.append("promo")
        if self.features.get("price", True):
            regs.append("price")
        if self.features.get("weather", True):
            regs.append("temperature")
        if self.features.get("holidays", True):
            regs.append("holiday")
        return regs

    def _frame(self, ex, i, lo, hi) -> pd.DataFrame:
        df = pd.DataFrame({"ds": ex["dates"][lo:hi]})
        for r in self._regressors():
            df[r] = ex[r][i, lo:hi]
        return df

    def fit(self, data: SeriesData, end: int) -> None:
        from prophet import Prophet
        from prophet.serialize import model_to_json
        data = self.clean(data, end)

        for name in ("prophet", "cmdstanpy"):
            logging.getLogger(name).setLevel(logging.ERROR)
        logging.getLogger("cmdstanpy").disabled = True

        ex = future_frame(data, end, self.features)
        lo = max(0, end - int(self.params["max_history_days"]))
        self.models = {}
        for i, key in enumerate(data.keys):
            df = self._frame(ex, i, lo, end)
            y = data.Y[i, lo:end].astype(float)
            y[data.censored[i, lo:end]] = np.nan  # дни дефицита – пропуск, а не «нулевой спрос»
            df["y"] = y
            if (df["y"] > 0).sum() < 30:
                continue
            m = Prophet(yearly_seasonality=True, weekly_seasonality=True, daily_seasonality=False,
                        changepoint_prior_scale=float(self.params["changepoint_prior_scale"]),
                        seasonality_prior_scale=float(self.params["seasonality_prior_scale"]),
                        seasonality_mode=self.params["seasonality_mode"], uncertainty_samples=0)
            m.add_seasonality(name="monthly", period=30.4375, fourier_order=4)  # зарплатные дни
            for r in self._regressors():
                if df[r].std() > 0:
                    m.add_regressor(r)
            m.fit(df)
            self.models[key] = model_to_json(m)

    def _predict_point(self, data: SeriesData, start: int, horizon: int) -> np.ndarray:
        from prophet.serialize import model_from_json

        ex = future_frame(data, start + horizon, self.features)
        out = seasonal_naive(data.Y[:, :start], horizon)
        for i, key in enumerate(data.keys):
            if key not in self.models:
                continue
            m = model_from_json(self.models[key])
            fut = self._frame(ex, i, start, start + horizon)
            out[i] = m.predict(fut)["yhat"].to_numpy()
        return out
