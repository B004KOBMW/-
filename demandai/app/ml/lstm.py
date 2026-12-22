"""Рекуррентная нейронная сеть LSTM (PyTorch): глобальная модель, на вход окно истории
и внешние факторы следующего дня, прогноз строится рекурсивно."""
from __future__ import annotations

import io

import numpy as np

from .base import Forecaster, future_frame, weekday_profile
from .dataset import SeriesData

SEQ_FEATS = 8   # y, promo, holiday, dow_sin, dow_cos, doy_sin, doy_cos, temperature
NEXT_FEATS = 11  # promo, holiday, dow_sin, dow_cos, doy_sin, doy_cos, temperature, price, недельный профиль ряда,
#                  середина и конец месяца (зарплатные дни); у моделей до версии 3.1 – первые 8


def _build_net(hidden: int, layers: int, dropout: float, next_feats: int = NEXT_FEATS):
    import torch
    from torch import nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(SEQ_FEATS, hidden, num_layers=layers, batch_first=True,
                                dropout=dropout if layers > 1 else 0.0)
            self.head = nn.Sequential(nn.Linear(hidden + next_feats, hidden), nn.ReLU(),
                                      nn.Linear(hidden, 1))

        def forward(self, seq, nxt):
            out, _ = self.lstm(seq)
            return self.head(torch.cat([out[:, -1, :], nxt], dim=1)).squeeze(1)

    return Net()


class LSTMForecaster(Forecaster):
    algorithm = "LSTM"
    refit_on_full = False  # модель работает по окну последних дней, переобучать на полном ряду не нужно
    default_params = {"window": 28, "hidden_size": 64, "num_layers": 1, "dropout": 0.1,
                      "epochs": 8, "batch_size": 512, "learning_rate": 0.002,
                      "max_samples": 150000, "max_history_days": 730, "clip_quantile": 0.99}

    def __init__(self, params=None, features=None):
        super().__init__(params, features)
        self.next_feats = NEXT_FEATS
        self.state: bytes | None = None
        self.temp_mu, self.temp_sd = 0.0, 1.0

    def _seq_tensor(self, Yn, ex, t, W):
        """Окно [t-W, t) для всех рядов: (S, W, SEQ_FEATS)."""
        S = Yn.shape[0]
        sl = slice(t - W, t)
        cal = ex["cal"]

        def bc(a):
            return np.broadcast_to(a[sl], (S, W))

        temp = (ex["temperature"][:, sl] - self.temp_mu) / self.temp_sd
        return np.stack([Yn[:, sl], ex["promo"][:, sl], ex["holiday"][:, sl], bc(cal["dow_sin"]),
                         bc(cal["dow_cos"]), bc(cal["doy_sin"]), bc(cal["doy_cos"]), temp], axis=2)

    def _next_tensor(self, ex, t, S, week=None, end: int = 0):
        cal = ex["cal"]
        temp = (ex["temperature"][:, t] - self.temp_mu) / self.temp_sd
        cols = [ex["promo"][:, t], ex["holiday"][:, t], np.full(S, cal["dow_sin"][t]),
                np.full(S, cal["dow_cos"][t]), np.full(S, cal["doy_sin"][t]),
                np.full(S, cal["doy_cos"][t]), temp, ex["price"][:, t]]
        if week is not None:
            dom = cal["dom"][t]
            cols += [week[:, (t - end) % 7], np.full(S, float(10 <= dom <= 14)), np.full(S, float(25 <= dom <= 29))]
        return np.column_stack(cols)

    def fit(self, data: SeriesData, end: int) -> None:
        import torch
        data = self.clean(data, end)

        torch.manual_seed(42)
        rng = np.random.default_rng(42)
        p = self.params
        W = int(p["window"])
        ex = future_frame(data, end, self.features)
        tt = ex["temperature"][:, :end]
        self.temp_mu, self.temp_sd = float(tt.mean()), float(tt.std() or 1.0)
        level = data.level(end)
        Yn = data.Y[:, :end] / level[:, None]
        S = data.n_series
        week = weekday_profile(data.Y, data.censored, end)
        t0 = max(W, end - int(p["max_history_days"]))
        ts = np.arange(t0, end)
        pairs = np.array([(s, t) for t in ts for s in range(S) if not data.censored[s, t]])
        if len(pairs) > p["max_samples"]:
            pairs = pairs[rng.choice(len(pairs), int(p["max_samples"]), replace=False)]
        # формирование обучающих примеров по шагам времени
        seq = np.empty((len(pairs), W, SEQ_FEATS), np.float32)
        nxt = np.empty((len(pairs), NEXT_FEATS), np.float32)
        tgt = np.empty(len(pairs), np.float32)
        order = np.argsort(pairs[:, 1], kind="stable")
        pairs = pairs[order]
        for t in np.unique(pairs[:, 1]):
            idx = np.where(pairs[:, 1] == t)[0]
            ss = pairs[idx, 0]
            seq[idx] = self._seq_tensor(Yn, ex, t, W)[ss]
            nxt[idx] = self._next_tensor(ex, t, S, week, end)[ss]
            tgt[idx] = Yn[ss, t]

        net = _build_net(int(p["hidden_size"]), int(p["num_layers"]), float(p["dropout"]))
        opt = torch.optim.Adam(net.parameters(), lr=float(p["learning_rate"]))
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=int(p["epochs"]))
        lossf = torch.nn.MSELoss()
        X1, X2, Yt = map(torch.from_numpy, (seq, nxt, tgt))
        bs = int(p["batch_size"])
        net.train()
        for _ in range(int(p["epochs"])):
            perm = torch.randperm(len(Yt))
            for i in range(0, len(Yt), bs):
                b = perm[i:i + bs]
                opt.zero_grad()
                loss = lossf(net(X1[b], X2[b]), Yt[b])
                loss.backward()
                opt.step()
            sched.step()
        buf = io.BytesIO()
        torch.save(net.state_dict(), buf)
        self.state = buf.getvalue()

    def _net(self):
        import torch

        net = _build_net(int(self.params["hidden_size"]), int(self.params["num_layers"]),
                         float(self.params["dropout"]), getattr(self, "next_feats", 8))
        net.load_state_dict(torch.load(io.BytesIO(self.state), weights_only=True))
        net.eval()
        return net

    def _predict_point(self, data: SeriesData, start: int, horizon: int) -> np.ndarray:
        import torch

        W = int(self.params["window"])
        S = data.n_series
        ex = future_frame(data, start + horizon, self.features)
        level = data.level(start)
        Yn = np.zeros((S, start + horizon))
        Yn[:, :start] = data.Y[:, :start] / level[:, None]
        week = weekday_profile(data.Y, data.censored, start) if getattr(self, "next_feats", 8) > 8 else None
        net = self._net()
        with torch.no_grad():
            for t in range(start, start + horizon):
                seq = torch.from_numpy(self._seq_tensor(Yn, ex, t, W).astype(np.float32))
                nxt = torch.from_numpy(self._next_tensor(ex, t, S, week, start).astype(np.float32))
                Yn[:, t] = np.clip(net(seq, nxt).numpy(), 0, None)
        return Yn[:, start:] * level[:, None]
