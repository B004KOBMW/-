"""Общий интерфейс моделей прогнозирования, метрики и доверительные интервалы."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from .dataset import SeriesData, calendar

Z80, Z95 = 1.2816, 1.9600


def metrics(actual: np.ndarray, pred: np.ndarray, mask: np.ndarray | None = None) -> dict[str, float]:
    """MAE, RMSE, MAPE, WAPE. mask=True – день исключается (дефицит: спрос неизвестен, продажи урезаны остатком)."""
    a, p = np.asarray(actual, float).ravel(), np.asarray(pred, float).ravel()
    if mask is not None:
        keep = ~np.asarray(mask, bool).ravel()
        a, p = a[keep], p[keep]
    if a.size == 0:
        return {"mae": float("nan"), "rmse": float("nan"), "mape": float("nan"), "wape": float("nan")}
    err = a - p
    nz = a > 0
    return {
        "mae": float(np.mean(np.abs(err))),
        "rmse": float(np.sqrt(np.mean(err ** 2))),
        # MAPE считается по дням с ненулевыми продажами (для редкого спроса ориентируйтесь на MAE)
        "mape": float(np.mean(np.abs(err[nz]) / a[nz]) * 100) if nz.any() else float("nan"),
        "wape": float(np.sum(np.abs(err)) / max(np.sum(np.abs(a)), 1e-9) * 100),
    }


def weekly_wape(actual: np.ndarray, pred: np.ndarray, mask: np.ndarray | None = None) -> float | None:
    """WAPE по недельным суммам каждого ряда – ошибка на том горизонте, на котором делают заказ.

    Дни дефицита исключаются и из факта, и из прогноза."""
    a, p = np.asarray(actual, float), np.asarray(pred, float)
    if mask is not None:
        a, p = np.where(mask, 0, a), np.where(mask, 0, p)
    weeks = a.shape[1] // 7
    if not weeks or a.sum() <= 0:
        return None
    a = a[:, :weeks * 7].reshape(len(a), weeks, 7).sum(axis=2)
    p = p[:, :weeks * 7].reshape(len(p), weeks, 7).sum(axis=2)
    return float(np.abs(a - p).sum() / max(a.sum(), 1e-9) * 100)


class Forecaster:
    """Базовый класс. Наследник реализует fit() и _predict_point()."""

    algorithm = "base"
    refit_on_full = True
    default_params: dict = {}

    def __init__(self, params: dict | None = None, features: dict | None = None):
        self.params = {**self.default_params, **(params or {})}
        self.features = features or {}
        self.rel_sigma: dict[tuple[int, int], float] = {}
        self.default_rel_sigma = 0.25
        self.test_len = 28

    # --- реализуется в наследниках
    def fit(self, data: SeriesData, end: int) -> None:
        raise NotImplementedError

    def _predict_point(self, data: SeriesData, start: int, horizon: int) -> np.ndarray:
        raise NotImplementedError

    # --- общие методы
    def clean(self, data: SeriesData, end: int) -> SeriesData:
        """Ограничивает разовые всплески (оптовые покупки) квантилем clip_quantile истории ряда за 2 года.

        На реальных данных один заказ на 600 штук иначе искажает уровень ряда на месяцы вперёд.
        Квантиль считается только по дням до end; метрики всегда считаются по исходным продажам."""
        q = self.params.get("clip_quantile")
        if not q or end < 28:
            return data
        cap = np.maximum(np.quantile(data.Y[:, max(0, end - 730):end], float(q), axis=1), 3.0)
        return replace(data, Y=np.minimum(data.Y, cap[:, None]))

    def predict(self, data: SeriesData, start: int | None = None, horizon: int = 30) -> np.ndarray:
        start = data.Y.shape[1] if start is None else start
        P = self._predict_point(self.clean(data, start), start, horizon)
        return np.clip(np.nan_to_num(P, nan=0.0), 0, None)

    def intervals(self, data: SeriesData, P: np.ndarray) -> dict[str, np.ndarray]:
        """Эмпирические интервалы: σ ряда оценивается по ошибкам на отложенной выборке."""
        S, H = P.shape
        rel = np.array([self.rel_sigma.get(k, self.default_rel_sigma) for k in data.keys])[:, None]
        h = np.arange(1, H + 1)[None, :]
        widen = np.minimum(np.sqrt(np.maximum(h / self.test_len, 1.0)), 2.0)
        sigma = rel * np.maximum(P, 1.0) * widen
        return {
            "lower_80": np.clip(P - Z80 * sigma, 0, None), "upper_80": P + Z80 * sigma,
            "lower_95": np.clip(P - Z95 * sigma, 0, None), "upper_95": P + Z95 * sigma,
        }

    def calibrate(self, data: SeriesData, actual: np.ndarray, pred: np.ndarray,
                  mask: np.ndarray | None = None) -> None:
        for i, k in enumerate(data.keys):
            keep = ~mask[i] if mask is not None else np.ones(actual.shape[1], bool)
            if keep.sum() < 5:
                continue
            denom = max(float(np.mean(pred[i][keep])), 1.0)
            r = actual[i][keep] - pred[i][keep]
            # оценка σ – по медианному отклонению и по среднеквадратичной ошибке, которая учитывает и смещение
            # прогноза; снизу – пуассоновский шум √среднего
            sigma = max(1.4826 * float(np.median(np.abs(r - np.median(r)))), 0.8 * float(np.sqrt(np.mean(r ** 2))),
                        float(np.sqrt(denom)))
            self.rel_sigma[k] = sigma / denom
        if self.rel_sigma:
            self.default_rel_sigma = float(np.median(list(self.rel_sigma.values())))


# Насколько ошибки прогноза связаны между собой: у одного товара в соседние дни сильно (если уровень спроса угадан
# неверно, он неверен весь месяц), у разных товаров в один день слабо. Проверено на трёх отложенных месяцах.
RHO_DAYS, RHO_SERIES = 0.7, 0.2


def spread(square_sum, plain_sum, rho: float):
    """Граница суммы нескольких прогнозов: между независимыми (√Σd²) и полностью связанными (Σd) ошибками."""
    return np.sqrt((1 - rho) * square_sum + rho * plain_sum ** 2)


def future_frame(data: SeriesData, total_len: int, use: dict) -> dict[str, np.ndarray]:
    """Экзогенные признаки на отрезке [0, total_len) от начала истории, включая будущие даты."""
    dates = pd.date_range(data.dates[0], periods=total_len, freq="D")
    T = data.Y.shape[1]
    S = data.n_series
    ex = data.exog(dates)
    promo = np.zeros((S, total_len))
    promo[:, :min(T, total_len)] = data.promo[:, :total_len]
    price = np.ones((S, total_len))
    price[:, :min(T, total_len)] = data.price_ratio[:, :total_len]
    if total_len > T:
        price[:, T:] = data.price_ratio[:, -1:]
    out = {"dates": dates, "cal": calendar(dates), "promo": promo, "price": price, **ex}
    if not use.get("promo", True):
        out["promo"] = np.zeros_like(promo)
    if not use.get("price", True):
        out["price"] = np.ones_like(price)
    if not use.get("holidays", True):
        out["holiday"] = np.zeros_like(out["holiday"])
    if not use.get("weather", True):
        out["temperature"] = np.zeros_like(out["temperature"])
    return out


def weekday_profile(Y: np.ndarray, censored: np.ndarray, end: int, weeks: int = 26) -> np.ndarray:
    """Собственный недельный профиль каждого ряда: (S, 7), среднее по дню недели / общее среднее.

    Дню с индексом t соответствует столбец (t − end) % 7.
    Дни дефицита не учитываются. Профиль сглажен к 1, чтобы редкий спрос не давал шумных значений."""
    n = min(end // 7, weeks) * 7
    if n == 0:
        return np.ones((Y.shape[0], 7))
    y = Y[:, end - n:end].reshape(Y.shape[0], -1, 7)
    ok = ~censored[:, end - n:end].reshape(Y.shape[0], -1, 7)
    cnt = ok.sum(axis=1)
    total = np.where(ok, y, 0).sum(axis=1)
    mean = np.maximum(total.sum(axis=1, keepdims=True) / np.maximum(cnt.sum(axis=1, keepdims=True), 1), 1e-6)
    prior = 2.0  # вес сглаживания, недель
    return (total / mean + prior) / (cnt + prior)


def seasonal_naive(Y: np.ndarray, horizon: int) -> np.ndarray:
    """Запасной прогноз для рядов, неизвестных модели: среднее по дню недели за 4 недели."""
    last = Y[:, -28:]
    reps = last.reshape(Y.shape[0], 4, 7).mean(axis=1) if last.shape[1] == 28 else last.mean(1, keepdims=True)
    if reps.shape[1] == 7:
        return np.tile(reps, (1, horizon // 7 + 1))[:, :horizon]
    return np.repeat(reps, horizon, axis=1)
