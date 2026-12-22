"""ORM-модели. Структура соответствует разделу 8 ТЗ (таблицы 14–18 и перечень остальных таблиц)."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, SectorScoped

ROLES = {
    "admin": "Администратор",
    "analyst": "Аналитик данных",
    "manager": "Менеджер по закупкам",
    "executive": "Руководитель",
}


STORE_TYPES = {
    "grocery": "Продукты",
    "electronics": "Цифровая техника",
    "clothing": "Одежда и обувь",
    "online": "Интернет-магазин",
}
# форматы магазинов датасета Kaggle; названия условные, по средней площади магазинов формата
STORE_FORMATS = {"st01": "Гипермаркет", "st02": "Супермаркет", "st03": "Минимаркет", "st04": "Универсам"}


def store_type_name(code: str | None) -> str:
    """Название типа магазина. Неизвестные форматы вида ST05 показываются как «Формат 5»."""
    code = code or ""
    if code in STORE_TYPES:
        return STORE_TYPES[code]
    if code.lower() in STORE_FORMATS:
        return STORE_FORMATS[code.lower()]
    if code.upper().startswith("ST") and code[2:].isdigit():
        return f"Формат {int(code[2:])}"
    return code


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(100))


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    email: Mapped[str | None] = mapped_column(String(120))
    full_name: Mapped[str | None] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(100))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    reset_token: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    role: Mapped[Role] = relationship(lazy="joined")


class ApiKey(Base):
    """Ключи внешних систем (ERP, планировщик) – раздел 4.1 ТЗ."""
    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    key_hash: Mapped[str] = mapped_column(String(100), unique=True)
    prefix: Mapped[str] = mapped_column(String(12))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Category(SectorScoped, Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("sector", "name", name="uq_category_sector"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))


class Store(SectorScoped, Base):
    __tablename__ = "stores"
    __table_args__ = (UniqueConstraint("sector", "code", name="uq_store_sector"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    city: Mapped[str | None] = mapped_column(String(80))
    region: Mapped[str | None] = mapped_column(String(80))
    store_type: Mapped[str] = mapped_column(String(20), default="grocery", server_default="grocery")


class Product(SectorScoped, Base):
    __tablename__ = "products"
    __table_args__ = (CheckConstraint("price >= 0", name="ck_products_price"),
                      UniqueConstraint("sector", "sku", name="uq_product_sector"))
    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    sku: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str] = mapped_column(String(200))
    unit: Mapped[str] = mapped_column(String(10), default="шт")
    price: Mapped[float] = mapped_column(Float, default=0)
    shelf_life: Mapped[int | None] = mapped_column(Integer)
    lead_time_days: Mapped[int] = mapped_column(Integer, default=2)
    pack_size: Mapped[int] = mapped_column(Integer, default=1)
    category: Mapped[Category | None] = relationship(lazy="joined")


class Sale(SectorScoped, Base):
    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("product_id", "store_id", "sale_date", name="uq_sales_day"),
        CheckConstraint("quantity >= 0", name="ck_sales_qty"),
        CheckConstraint("revenue >= 0", name="ck_sales_revenue"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), index=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), index=True)
    sale_date: Mapped[date] = mapped_column(Date, index=True)
    quantity: Mapped[float] = mapped_column(Float)
    revenue: Mapped[float] = mapped_column(Float, default=0)
    stock_left: Mapped[float | None] = mapped_column(Float)
    is_promo: Mapped[bool] = mapped_column(Boolean, default=False)
    price: Mapped[float | None] = mapped_column(Float)


class ExternalFactor(Base):
    __tablename__ = "external_factors"
    __table_args__ = (UniqueConstraint("factor_date", "region", name="uq_factor_day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    factor_date: Mapped[date] = mapped_column(Date, index=True)
    region: Mapped[str] = mapped_column(String(80))
    temperature: Mapped[float | None] = mapped_column(Float)
    precipitation: Mapped[float | None] = mapped_column(Float)
    is_holiday: Mapped[bool] = mapped_column(Boolean, default=False)


class ImportLog(SectorScoped, Base):
    __tablename__ = "import_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    data_type: Mapped[str] = mapped_column(String(30))
    source: Mapped[str] = mapped_column(String(200))
    rows_total: Mapped[int] = mapped_column(Integer, default=0)
    rows_loaded: Mapped[int] = mapped_column(Integer, default=0)
    rows_rejected: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20))
    message: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class MLModel(SectorScoped, Base):
    __tablename__ = "ml_models"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    algorithm: Mapped[str] = mapped_column(String(50))
    version: Mapped[str] = mapped_column(String(20))
    hyperparams: Mapped[dict | None] = mapped_column(JSON)
    features: Mapped[dict | None] = mapped_column(JSON)
    mape: Mapped[float | None] = mapped_column(Float)
    rmse: Mapped[float | None] = mapped_column(Float)
    mae: Mapped[float | None] = mapped_column(Float)
    wape: Mapped[float | None] = mapped_column(Float)
    wape_week: Mapped[float | None] = mapped_column(Float)  # WAPE по недельным суммам, прогноз сразу на 4 недели
    wape_7d: Mapped[float | None] = mapped_column(Float)    # то же, но прогноз на 7 дней вперёд, обновляется каждую неделю
    wape_total: Mapped[float | None] = mapped_column(Float)  # то же, что wape_7d, по сумме всех товаров направления
    dataset_ref: Mapped[str | None] = mapped_column(String(200))
    artifact_uri: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class TrainingJob(SectorScoped, Base):
    __tablename__ = "training_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    algorithm: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued, running, done, error
    trigger: Mapped[str] = mapped_column(String(20), default="manual")  # manual, schedule, api
    hyperparams: Mapped[dict | None] = mapped_column(JSON)
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ml_models.id"))
    message: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ForecastRequest(SectorScoped, Base):
    __tablename__ = "forecast_requests"
    __table_args__ = (CheckConstraint("horizon_days BETWEEN 1 AND 365", name="ck_horizon"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ml_models.id"))
    store_id: Mapped[int | None] = mapped_column(ForeignKey("stores.id"))
    store_type: Mapped[str | None] = mapped_column(String(20))
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id"))
    product_ids: Mapped[list | None] = mapped_column(JSON)
    horizon_days: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="new")
    message: Mapped[str | None] = mapped_column(Text)
    duration_sec: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    model: Mapped[MLModel | None] = relationship(lazy="joined")


class ForecastResult(SectorScoped, Base):
    __tablename__ = "forecast_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("forecast_requests.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"))
    forecast_date: Mapped[date] = mapped_column(Date, index=True)
    predicted_qty: Mapped[float] = mapped_column(Float)
    lower_80: Mapped[float] = mapped_column(Float)
    upper_80: Mapped[float] = mapped_column(Float)
    lower_95: Mapped[float] = mapped_column(Float)
    upper_95: Mapped[float] = mapped_column(Float)
    actual_qty: Mapped[float | None] = mapped_column(Float)


class Recommendation(SectorScoped, Base):
    __tablename__ = "recommendations"
    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("forecast_requests.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"))
    current_stock: Mapped[float] = mapped_column(Float)
    forecast_demand: Mapped[float] = mapped_column(Float)
    safety_stock: Mapped[float] = mapped_column(Float)
    reorder_point: Mapped[float] = mapped_column(Float)
    recommended_qty: Mapped[float] = mapped_column(Float)
    final_qty: Mapped[float] = mapped_column(Float)
    order_date: Mapped[date] = mapped_column(Date)
    coverage_days: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="new")  # new, approved, rejected, sent
    comment: Mapped[str | None] = mapped_column(Text)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
    product: Mapped[Product] = relationship(lazy="joined")
    store: Mapped[Store] = relationship(lazy="joined")


class Report(SectorScoped, Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    report_type: Mapped[str] = mapped_column(String(40))
    file_format: Mapped[str] = mapped_column(String(10))
    file_path: Mapped[str] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    username: Mapped[str | None] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(60))
    details: Mapped[str | None] = mapped_column(Text)
    level: Mapped[str] = mapped_column(String(10), default="info")  # info, error
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    role_code: Mapped[str | None] = mapped_column(String(20))
    message: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Setting(Base):
    """Хранилище настроек: признаки модели, расписание переобучения, интеграции."""
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict | list | str | None] = mapped_column(JSON)
