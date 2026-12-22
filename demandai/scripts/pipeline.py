"""Полный конвейер: наборы данных → база → обучение моделей → прогноз → отчёт по каждому направлению.

    python -m scripts.pipeline --out report

База создаётся там же, где её ищет приложение (DATABASE_URL / DATA_DIR)."""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd
from sqlalchemy import func, select

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.migrate import convert_to_tenge, migrate
from app.ml.registry import model_details
from app.models import MLModel, Product, Sale, Store, TrainingJob
from app.sectors import SECTORS, sector_name, use_sector
from app.seed import apply_names, ensure_forecast, seed, train_missing
from app.services.reports import forecast_table
from app.services.settings_store import get_setting


def _n(v, digits=1) -> str:
    return "–" if v is None else f"{v:.{digits}f}".replace(".", ",")


def build_report(db) -> tuple[str, dict]:
    """Раздел отчёта по текущему направлению."""
    ds = get_setting(db, "dataset")
    dmin, dmax, rows = db.execute(select(func.min(Sale.sale_date), func.max(Sale.sale_date),
                                         func.count(Sale.id))).one()
    models = sorted(db.scalars(select(MLModel)), key=lambda m: m.wape_7d if m.wape_7d is not None else m.wape)
    info = {"name": sector_name(), "dataset": ds, "sales_rows": rows, "date_from": str(dmin), "date_to": str(dmax),
            "products": db.scalar(select(func.count(Product.id))),
            "stores": db.scalar(select(func.count(Store.id))), "models": []}
    lines = [f"### {sector_name()}: {ds['name']}", "",
             f"Источник: {ds['url'] or 'локальные файлы'}. Лицензия: {ds['license'] or '–'}.", "",
             f"База: {rows} записей о продажах, товаров – {info['products']}, магазинов – {info['stores']}, "
             f"период {dmin} – {dmax}.", "",
             "| Модель | На неделю вперёд, % | По всему спросу, % | На 4 недели, % | По дням, % | MAPE*, % | MAE | RMSE | Активная |",
             "|---|---|---|---|---|---|---|---|---|"]
    baseline = None
    for m in models:
        det = model_details(m)
        baseline = det["baseline"]
        info["models"].append({"name": m.name, "algorithm": m.algorithm, "wape_7d": m.wape_7d, "wape_total": m.wape_total,
                               "wape_week": m.wape_week, "wape": m.wape, "mape": m.mape, "mae": m.mae, "rmse": m.rmse,
                               "active": m.is_active, "regular_series": det["regular_series"],
                               "rare_series": det["rare_series"], "by_store_type": det["by_store_type"],
                               "train_seconds": det["train_seconds"]})
        lines.append(f"| {m.name} | {_n(m.wape_7d)} | {_n(m.wape_total)} | {_n(m.wape_week)} | {_n(m.wape)} | {_n(m.mape)} | "
                     f"{_n(m.mae, 2)} | {_n(m.rmse, 2)} | {'да' if m.is_active else ''} |")
    if baseline:
        info["baseline"] = baseline
        b = baseline
        lines.append(f"| Простой расчёт по средним | {_n(b.get('wape_7d'))} | {_n(b.get('wape_total'))} | {_n(b['wape_week'])} | "
                     f"{_n(b['wape'])} | {_n(b['mape'])} | {_n(b['mae'], 2)} | {_n(b['rmse'], 2)} | |")
    return "\n".join(lines) + "\n", info


NOTE = """
Все ошибки измерены на последних 28 днях, которых модели не видели при обучении. «На неделю вперёд» – ошибка (WAPE)
недельных сумм по каждому товару, прогноз обновляется раз в неделю. «По всему спросу» – то же для суммы всех товаров.

\\* MAPE считается только по рядам с регулярным спросом.
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=Path("report"), help="папка для отчёта и прогноза")
    ap.add_argument("--horizon", type=int, default=30)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    Base.metadata.create_all(engine)
    migrate(engine)
    args.out.mkdir(parents=True, exist_ok=True)
    texts, infos, forecasts = ["## DemandAI: данные и модели\n"], {}, []
    with SessionLocal() as db:
        convert_to_tenge(db)
        seed(db)
        apply_names(db)
        train_missing(db)
        failed = [j for j in db.scalars(select(TrainingJob).execution_options(all_sectors=True)) if j.status != "done"]
        if failed:
            raise SystemExit("Обучение завершилось с ошибкой: " + "; ".join(f"{j.sector}, {j.algorithm}: {j.message}" for j in failed))
        for sector in SECTORS:
            with use_sector(sector):
                if not db.scalar(select(Sale.id).limit(1)):
                    continue
                req = ensure_forecast(db, args.horizon, rebuild=True)
                if req is None:
                    raise SystemExit(f"{sector_name()}: прогноз не построен")
                text, infos[sector] = build_report(db)
                texts.append(text)
                table = forecast_table(db, req.id)
                table.insert(0, "Направление", sector_name())
                forecasts.append(table)
    report = "\n".join(texts) + NOTE
    (args.out / "report.md").write_text(report, encoding="utf-8")
    (args.out / "metrics.json").write_text(json.dumps(infos, ensure_ascii=False, indent=2), encoding="utf-8")
    pd.concat(forecasts).to_csv(args.out / "forecast.csv", index=False, encoding="utf-8-sig")
    engine.dispose()
    print(report)
    print("База:", settings.database_url.split("@")[-1])


if __name__ == "__main__":
    main()
