"""Полный конвейер: датасет → база данных → обучение трёх моделей → прогноз → отчёт.

    python -m scripts.pipeline --out report

База создаётся там же, где её ищет приложение (DATABASE_URL / DATA_DIR)."""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from sqlalchemy import func, select

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.ml.registry import model_details
from app.models import ForecastRequest, MLModel, Product, Sale, Store, TrainingJob
from app.seed import seed
from app.services.forecasting import run_forecast
from app.services.reports import forecast_table
from app.services.settings_store import get_setting


def _n(v, digits=1) -> str:
    return "–" if v is None else f"{v:.{digits}f}".replace(".", ",")


def build_report(db) -> tuple[str, dict]:
    ds = get_setting(db, "dataset")
    dmin, dmax, rows = db.execute(select(func.min(Sale.sale_date), func.max(Sale.sale_date),
                                         func.count(Sale.id))).one()
    models = list(db.scalars(select(MLModel).order_by(MLModel.wape)))
    info = {"dataset": ds, "sales_rows": rows, "date_from": str(dmin), "date_to": str(dmax),
            "products": db.scalar(select(func.count(Product.id))),
            "stores": db.scalar(select(func.count(Store.id))), "models": []}
    lines = [f"## DemandAI: {ds['name']}", "",
             f"Источник: {ds['url'] or 'локальные файлы'}. Лицензия: {ds['license'] or '–'}.", "",
             f"База: {rows} записей о продажах, {info['products']} товаров, {info['stores']} магазинов, "
             f"период {dmin} – {dmax}.", "",
             "| Модель | WAPE по неделям, % | WAPE по дням, % | MAPE*, % | MAE | RMSE | Активная |", "|---|---|---|---|---|---|---|"]
    baseline = None
    for m in models:
        det = model_details(m)
        baseline = det["baseline"]
        info["models"].append({"name": m.name, "algorithm": m.algorithm, "mape": m.mape, "wape": m.wape, "wape_week": m.wape_week,
                               "mae": m.mae, "rmse": m.rmse, "active": m.is_active,
                               "regular_series": det["regular_series"], "rare_series": det["rare_series"],
                               "by_store_type": det["by_store_type"], "train_seconds": det["train_seconds"]})
        lines.append(f"| {m.name} | {_n(m.wape_week)} | {_n(m.wape)} | {_n(m.mape)} | {_n(m.mae, 2)} | {_n(m.rmse, 2)} | "
                     f"{'да' if m.is_active else ''} |")
    if baseline:
        info["baseline"] = baseline
        lines.append(f"| Наивный прогноз | {_n(baseline['wape_week'])} | {_n(baseline['wape'])} | {_n(baseline['mape'])} | "
                     f"{_n(baseline['mae'], 2)} | {_n(baseline['rmse'], 2)} | |")
    lines += ["", "\\* MAPE считается по рядам с регулярным спросом. Проверка на последних 28 днях истории."]
    return "\n".join(lines) + "\n", info


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("report"), help="папка для отчёта и прогноза")
    ap.add_argument("--horizon", type=int, default=30)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    Base.metadata.create_all(engine)
    args.out.mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        seed(db)
        failed = [j for j in db.scalars(select(TrainingJob)) if j.status != "done"]
        if failed:
            raise SystemExit("Обучение завершилось с ошибкой: " + "; ".join(f"{j.algorithm}: {j.message}" for j in failed))
        req = ForecastRequest(horizon_days=args.horizon)
        db.add(req)
        db.commit()
        run_forecast(db, req)
        if req.status != "done":
            raise SystemExit(f"Прогноз не построен: {req.message}")
        text, info = build_report(db)
        (args.out / "report.md").write_text(text, encoding="utf-8")
        (args.out / "metrics.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        forecast_table(db, req.id).to_csv(args.out / "forecast.csv", index=False, encoding="utf-8-sig")
    engine.dispose()
    print(text)
    print("База:", settings.database_url.split("@")[-1])


if __name__ == "__main__":
    main()
