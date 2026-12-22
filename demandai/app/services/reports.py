"""KPI-дашборд, сводные отчёты и экспорт в XLSX/PDF/CSV (FR-08, FR-09)."""
from __future__ import annotations

import io
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import BASE_DIR
from ..models import (Category, ForecastResult, MLModel, Product, Recommendation, Sale, Store,
                      store_type_name)
from ..sectors import sector_name
from .settings_store import get_setting


def _sales_df(db: Session, date_from: date | None = None, date_to: date | None = None,
              store_id: int | None = None, category_id: int | None = None,
              store_type: str | None = None) -> pd.DataFrame:
    q = (select(Sale.sale_date, Sale.quantity, Sale.revenue, Sale.stock_left, Sale.product_id, Sale.store_id,
                Product.sku, Product.name.label("product"), Category.name.label("category"),
                Store.name.label("store"), Store.store_type)
         .join(Product, Product.id == Sale.product_id)
         .outerjoin(Category, Category.id == Product.category_id)
         .join(Store, Store.id == Sale.store_id))
    if date_from:
        q = q.where(Sale.sale_date >= date_from)
    if date_to:
        q = q.where(Sale.sale_date <= date_to)
    if store_id:
        q = q.where(Sale.store_id == store_id)
    if category_id:
        q = q.where(Product.category_id == category_id)
    if store_type:
        q = q.where(Store.store_type == store_type)
    df = pd.DataFrame(db.execute(q).all())
    if df.empty:
        return pd.DataFrame(columns=["sale_date", "quantity", "revenue", "stock_left", "product_id", "store_id",
                                     "sku", "product", "category", "store", "store_type"])
    df["store_type"] = df["store_type"].map(store_type_name)
    df["sale_date"] = pd.to_datetime(df["sale_date"])
    df["category"] = df["category"].fillna("Без категории")
    return df


def last_sales_date(db: Session) -> date | None:
    return db.scalar(select(func.max(Sale.sale_date)))


def currency(db: Session) -> str:
    return get_setting(db, "dataset").get("currency") or "₸"


def has_stock(db: Session) -> bool:
    """Есть ли в данных направления остатки на складе. У наборов интернет-магазинов их нет."""
    return db.scalar(select(Sale.id).where(Sale.stock_left.is_not(None)).limit(1)) is not None


def model_error(m: MLModel | None) -> float | None:
    """Ошибка по недельным суммам для прогноза на неделю вперёд. У моделей до версии 6.0 – для прогноза на 4 недели."""
    if m is None:
        return None
    return next((v for v in (m.wape_7d, m.wape_week, m.wape) if v is not None), None)


class Periods:
    """Выбранный период и такой же до него. Дни, за которые в источнике нет данных, в сравнение не входят."""

    def __init__(self, db: Session, days: int):
        self.end = last_sales_date(db)
        if not self.end:
            return
        since = self.end - timedelta(days=2 * days - 1)
        known = sorted(db.scalars(select(Sale.sale_date).where(Sale.sale_date >= since).distinct()))
        self.start = max(self.end - timedelta(days=days - 1), known[0])
        self.prev_start = self.start - timedelta(days=days)
        self.days = (self.end - self.start).days + 1
        self.known = [d for d in known if d >= self.start]
        self.n, self.n_prev = len(self.known), len([d for d in known if d < self.start])
        # сравнение имеет смысл, если до периода есть хотя бы половина такого же срока
        self.comparable = self.n_prev >= 0.5 * self.n

    def change(self, now: float, before: float) -> float | None:
        """Изменение средних продаж за день, %."""
        if not self.comparable or not before:
            return None
        return round((now / self.n) / (before / self.n_prev) * 100 - 100, 1)

    def as_dict(self) -> dict:
        return {"from": self.start.isoformat(), "to": self.end.isoformat(), "days": self.days,
                "days_with_data": self.n, "prev_days": self.n_prev if self.comparable else None}


def kpi(db: Session, days: int = 90, store_id: int | None = None, category_id: int | None = None,
        store_type: str | None = None) -> dict:
    pr = Periods(db, days)
    if not pr.end:
        return {"empty": True}
    end, start, days = pr.end, pr.start, pr.n
    df = _sales_df(db, pr.prev_start, end, store_id, category_id, store_type)
    cur = df[df["sale_date"] >= pd.Timestamp(start)]
    prev = df[df["sale_date"] < pd.Timestamp(start)]

    with_stock = cur.dropna(subset=["stock_left"])
    stockout = float((with_stock["stock_left"] <= 0).mean() * 100) if len(with_stock) else None
    prev_ws = prev.dropna(subset=["stock_left"])
    prev_stockout = float((prev_ws["stock_left"] <= 0).mean() * 100) if len(prev_ws) else None
    avg_stock = with_stock.groupby("sale_date")["stock_left"].sum().mean() if len(with_stock) else None
    units = float(cur["quantity"].sum())
    turnover = units / avg_stock if avg_stock else None
    days_of_supply = (avg_stock / (units / days)) if avg_stock and units else None

    active = db.scalar(select(MLModel).where(MLModel.is_active))
    # точность показываем по недельным суммам: именно на неделю вперёд рассчитывают заказ
    week_err = model_error(active)
    total_err = active.wape_total if active else None
    fr = pd.DataFrame(db.execute(select(ForecastResult.predicted_qty, ForecastResult.actual_qty)
                                 .where(ForecastResult.actual_qty.is_not(None))).all())
    realized = None
    if not fr.empty and (fr["actual_qty"] > 0).any():
        nz = fr[fr["actual_qty"] > 0]
        realized = float((np.abs(nz["actual_qty"] - nz["predicted_qty"]) / nz["actual_qty"]).mean() * 100)

    daily = cur.groupby("sale_date").agg(quantity=("quantity", "sum"), revenue=("revenue", "sum"))
    if len(daily):
        # день без единой записи у всего направления – пропуск в источнике (null), а не нулевые продажи
        daily = daily.reindex(pd.DatetimeIndex(pr.known), fill_value=0).reindex(pd.date_range(start, end))
    series = lambda c, n: [None if pd.isna(v) else round(float(v), n) for v in daily[c]]
    by_cat = cur.groupby("category").agg(quantity=("quantity", "sum"), revenue=("revenue", "sum")).reset_index()
    by_store = cur.groupby("store").agg(quantity=("quantity", "sum"), revenue=("revenue", "sum")).reset_index()
    by_type = cur.groupby("store_type").agg(quantity=("quantity", "sum"), revenue=("revenue", "sum")).reset_index()
    top = (cur.groupby(["sku", "product"]).agg(quantity=("quantity", "sum"), revenue=("revenue", "sum"))
           .reset_index().sort_values("revenue", ascending=False).head(10))
    so_by_store = (with_stock.assign(so=with_stock["stock_left"] <= 0).groupby("store")["so"].mean() * 100
                   ).round(2).reset_index() if len(with_stock) else pd.DataFrame(columns=["store", "so"])
    # как и на странице закупок, считаются позиции только последнего расчёта, а не всех прошлых
    recs = db.scalars(select(Recommendation).where(
        Recommendation.request_id == select(func.max(Recommendation.request_id)).scalar_subquery())).all()
    return {
        "period": pr.as_dict(),
        "cards": {
            "revenue": round(float(cur["revenue"].sum()), 2),
            "revenue_change": pr.change(cur["revenue"].sum(), prev["revenue"].sum()),
            "units": round(units, 1),
            "units_change": pr.change(units, prev["quantity"].sum()),
            "avg_price": round(float(cur["revenue"].sum()) / units, 2) if units else None,
            "avg_price_change": (round((cur["revenue"].sum() / units) / (prev["revenue"].sum() / prev["quantity"].sum())
                                       * 100 - 100, 1) if units and pr.comparable and prev["quantity"].sum()
                                 and prev["revenue"].sum() else None),
            "model_wape": active.wape if active else None,
            "model_mape": active.mape if active else None,
            "forecast_accuracy": (round(max(0.0, 100 - week_err), 2) if week_err is not None else None),
            "accuracy_total": (round(max(0.0, 100 - total_err), 2) if total_err is not None else None),
            "active_model": active.name if active else None,
            "realized_mape": round(realized, 2) if realized is not None else None,
            "stockout_rate": round(stockout, 2) if stockout is not None else None,
            "stockout_change": (round(stockout - prev_stockout, 2)
                                if stockout is not None and prev_stockout is not None else None),
            "inventory_turnover": round(turnover, 2) if turnover else None,
            "days_of_supply": round(days_of_supply, 1) if days_of_supply else None,
            "recommendations_open": sum(1 for r in recs if r.status == "new"),
            "recommendations_approved": sum(1 for r in recs if r.status in ("approved", "sent")),
        },
        "daily": {"dates": [d.date().isoformat() for d in daily.index],
                  "quantity": series("quantity", 1), "revenue": series("revenue", 2)},
        "by_category": by_cat.round(2).to_dict("records"),
        "by_store": by_store.round(2).to_dict("records"),
        "by_store_type": by_type.round(2).to_dict("records"),
        "stockout_by_store": so_by_store.rename(columns={"so": "stockout_rate"}).to_dict("records"),
        "top_products": top.round(2).to_dict("records"),
    }


def sales_summary(db: Session, date_from: date | None, date_to: date | None, group_by: str = "category",
                  period: str = "M", store_id: int | None = None, category_id: int | None = None,
                  store_type: str | None = None) -> pd.DataFrame:
    df = _sales_df(db, date_from, date_to, store_id, category_id, store_type)
    if df.empty:
        return pd.DataFrame()
    df["Период"] = df["sale_date"].dt.to_period(period).astype(str)
    key = {"category": "category", "store": "store", "product": "product",
           "store_type": "store_type"}.get(group_by, "category")
    out = (df.groupby(["Период", key]).agg(units=("quantity", "sum"), revenue=("revenue", "sum"),
                                         stockout_days=("stock_left", lambda s: int((s <= 0).sum())))
           .reset_index())
    names = {"category": "Категория", "store": "Магазин", "product": "Товар", "store_type": "Тип магазина"}
    if not df["stock_left"].notna().any():
        out = out.drop(columns="stockout_days")          # остатков в данных нет – колонка была бы из одних нулей
    return out.rename(columns={key: names[key], "units": "Продано, ед.", "revenue": f"Выручка, {currency(db)}",
                               "stockout_days": "Дней без остатка"}).round(2)


def forecast_table(db: Session, req_id: int) -> pd.DataFrame:
    q = (select(ForecastResult.forecast_date, Product.sku, Product.name, Store.name, ForecastResult.predicted_qty,
                ForecastResult.lower_80, ForecastResult.upper_80, ForecastResult.lower_95,
                ForecastResult.upper_95, ForecastResult.actual_qty)
         .join(Product, Product.id == ForecastResult.product_id).join(Store, Store.id == ForecastResult.store_id)
         .where(ForecastResult.request_id == req_id)
         .order_by(Product.sku, Store.name, ForecastResult.forecast_date))
    return pd.DataFrame(db.execute(q).all(), columns=["Дата", "SKU", "Товар", "Магазин", "Прогноз",
                                                      "Нижн. 80%", "Верхн. 80%", "Нижн. 95%", "Верхн. 95%",
                                                      "Факт"])


def recommendations_table(db: Session, req_id: int | None = None, status: str | None = None) -> pd.DataFrame:
    q = select(Recommendation)
    if req_id:
        q = q.where(Recommendation.request_id == req_id)
    if status:
        q = q.where(Recommendation.status == status)
    rows = [{"SKU": r.product.sku, "Товар": r.product.name, "Магазин": r.store.name,
             "Тип магазина": store_type_name(r.store.store_type),
             "Остаток": r.current_stock, "Спрос за период": r.forecast_demand,
             "Страховой запас": r.safety_stock, "Точка заказа": r.reorder_point,
             "Рекомендовано": r.recommended_qty, "К заказу": r.final_qty,
             "Дата заказа": r.order_date, "Покрытие, дн.": r.coverage_days, "Статус": r.status}
            for r in db.scalars(q.order_by(Recommendation.order_date))]
    return pd.DataFrame(rows)


def models_table(db: Session) -> pd.DataFrame:
    rows = [{"Модель": m.name, "Алгоритм": m.algorithm, "MAPE, %": m.mape, "Ошибка на неделю вперёд, %": m.wape_7d,
             "Ошибка на 4 недели вперёд, %": m.wape_week, "WAPE по дням, %": m.wape, "RMSE": m.rmse,
             "MAE": m.mae, "Активна": "да" if m.is_active else "", "Создана": m.created_at,
             "Набор данных": m.dataset_ref}
            for m in db.scalars(select(MLModel).order_by(MLModel.created_at.desc()))]
    return pd.DataFrame(rows)


def kpi_table(db: Session) -> pd.DataFrame:
    k = kpi(db)
    if k.get("empty"):
        return pd.DataFrame()
    cur = currency(db)
    names = {"revenue": f"Выручка, {cur}", "revenue_change": "Изменение выручки, %", "units": "Продано, ед.",
             "units_change": "Изменение продаж, %", "model_wape": "WAPE активной модели по дням, %",
             "model_mape": "MAPE активной модели, %",
             "avg_price": f"Средняя цена продажи, {cur}", "avg_price_change": "Изменение средней цены, %",
             "forecast_accuracy": "Точность прогноза на неделю вперёд по товарам, %",
             "accuracy_total": "Точность прогноза на неделю вперёд в целом, %", "active_model": "Активная модель",
             "realized_mape": "Фактическая MAPE прогнозов, %", "stockout_rate": "Уровень дефицита, %",
             "stockout_change": "Изменение дефицита, п.п.", "inventory_turnover": "Оборачиваемость запасов",
             "days_of_supply": "Запас в днях", "recommendations_open": "Рекомендаций на рассмотрении",
             "recommendations_approved": "Рекомендаций утверждено"}
    return pd.DataFrame([{"Показатель": names[k2], "Значение": v} for k2, v in k["cards"].items() if v is not None])


# ---------------------------------------------------------------- экспорт
def export(df: pd.DataFrame, fmt: str, title: str) -> tuple[bytes, str]:
    fmt, title = fmt.lower(), f"{title}: {sector_name()}"
    if fmt == "csv":
        return df.to_csv(index=False, sep=";").encode("utf-8-sig"), "text/csv"
    if fmt == "xlsx":
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as xw:
            df.to_excel(xw, index=False, sheet_name="Отчёт")
            ws = xw.sheets["Отчёт"]
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col[:200]) + 2
                ws.column_dimensions[col[0].column_letter].width = min(width, 40)
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if fmt == "pdf":
        return _pdf(df, title), "application/pdf"
    raise ValueError("Формат должен быть xlsx, csv или pdf")


def _cell(v) -> str:
    """Числа в PDF пишутся с пробелами между разрядами: 1 234 567,5."""
    if v is None or pd.isna(v):
        return ""
    if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool):
        s = f"{float(v):,.2f}".rstrip("0").rstrip(".")
        return s.replace(",", "\u00a0").replace(".", ",")
    return str(v)


def _pdf(df: pd.DataFrame, title: str) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    fonts = BASE_DIR / "app" / "assets" / "fonts"
    if "DejaVu" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVu", str(fonts / "DejaVuSans.ttf")))
        pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(fonts / "DejaVuSans-Bold.ttf")))
    styles = getSampleStyleSheet()
    styles["Title"].fontName = "DejaVu-Bold"
    styles["Normal"].fontName = "DejaVu"
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24,
                            bottomMargin=24, title=title)
    limit = 1000
    shown = df.head(limit)
    data = [list(map(str, shown.columns))] + [[_cell(v) for v in row] for row in shown.itertuples(index=False)]
    tbl = Table(data, repeatRows=1)
    tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), "DejaVu"), ("FONTNAME", (0, 0), (-1, 0), "DejaVu-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f4e79")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f5f9")]),
    ]))
    story = [Paragraph(title, styles["Title"]),
             Paragraph(f"ИС «DemandAI» · сформировано {datetime.now():%d.%m.%Y %H:%M}", styles["Normal"]),
             Spacer(1, 10), tbl]
    if len(df) > limit:
        story.append(Paragraph(f"Показаны первые {limit} из {len(df)} строк. Полные данные – в XLSX/CSV.",
                               styles["Normal"]))
    doc.build(story)
    return buf.getvalue()
