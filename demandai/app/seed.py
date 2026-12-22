"""Начальное заполнение БД: роли, демо-пользователи и пример данных."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import settings
from .models import (ROLES, Category, ExternalFactor, ForecastRequest, ForecastResult, MLModel, Product,
                     Recommendation, Role, Sale, Store, TrainingJob, User)
from .security import hash_password
from .services.importer import import_dataframe, read_table
from .services.integrations import refresh_external_factors
from .services.settings_store import get_setting, set_setting

log = logging.getLogger("demandai")

DEMO_USERS = [
    ("admin", "admin123", "admin", "Администратор системы"),
    ("analyst", "analyst123", "analyst", "Аналитик данных"),
    ("manager", "manager123", "manager", "Менеджер по закупкам"),
    ("director", "director123", "executive", "Руководитель"),
]


def ensure_roles(db: Session) -> None:
    for code, name in ROLES.items():
        if not db.scalar(select(Role).where(Role.code == code)):
            db.add(Role(code=code, name=name))
    db.commit()


# Отпечатки прежних синтетических демо-данных (строк, сумма продаж): версии 2.0–3.0 и 3.1
OLD_DEMO = {(49640, 1947221), (49640, 2125794)}
DEMO_META = {"code": "demo", "name": "Синтетические демо-данные", "currency": "₸", "country": "KZ",
             "synthetic": True, "note": "созданы скриптом, реальных продаж в них нет"}


def dataset_source() -> tuple[Path, dict]:
    """Папка с файлами для загрузки и описание набора. Если Kaggle недоступен – синтетический пример."""
    if settings.dataset == "kaggle":
        try:
            from .datasets.kaggle import prepare
            meta = prepare(settings.dataset_dir)
            return settings.dataset_dir, meta
        except Exception as exc:  # noqa: BLE001
            if settings.dataset_required:
                raise
            log.warning("Датасет Kaggle не загружен (%s). Используются синтетические демо-данные.", exc)
    return settings.sample_dir, DEMO_META


def refresh_old_demo(db: Session) -> bool:
    """Заменяет прежние синтетические демо-данные датасетом Kaggle, если пользователь их не менял.

    Срабатывает только при точном совпадении отпечатка: свои загруженные данные не затрагиваются.
    Перед заменой база копируется в data/backups. Пользователи, роли и настройки сохраняются."""
    if settings.dataset != "kaggle" or not settings.seed_demo or not settings.train_on_seed:
        return False
    rows, qty = db.execute(select(func.count(Sale.id), func.sum(Sale.quantity))).one()
    if (rows, round(qty or 0)) not in OLD_DEMO:
        return False
    if db.get_bind().dialect.name != "sqlite":
        log.warning("В базе синтетические демо-данные. Чтобы получить датасет Kaggle, создайте пустую базу.")
        return False
    if dataset_source()[1].get("synthetic"):
        return False  # Kaggle недоступен – оставляем всё как есть
    import sqlite3
    path = settings.backup_dir / f"demandai_before_kaggle_{datetime.now():%Y%m%d_%H%M%S}.db"
    copy = sqlite3.connect(path)
    try:
        db.connection().connection.driver_connection.backup(copy)
    finally:
        copy.close()
    log.info("Синтетические демо-данные заменяются датасетом Kaggle. Копия прежней базы: %s", path)
    # прогнозы, модели и справочники относятся к прежним данным
    for table in (Recommendation, ForecastResult, ForecastRequest, TrainingJob, MLModel, Sale, ExternalFactor,
                  Product, Store, Category):
        db.execute(delete(table))
    db.commit()
    return True


def apply_names(db: Session) -> int:
    """Даёт понятные названия базе с датасетом Kaggle, созданной до версии 5.0.

    Меняются только прежние автоматические названия («Товар P0103», «Группа H0003», «Магазин S0085 (формат 1)»):
    то, что пользователь переименовал сам, остаётся. Идентификаторы прежние, поэтому модели и прогнозы не сбиваются."""
    from .datasets import kaggle_names as names
    ds = get_setting(db, "dataset")
    if ds.get("code") != "kaggle":
        return 0
    n = 0
    for p in db.scalars(select(Product)):
        if p.name == f"Товар {p.sku}" and p.name != names.product_name(p.sku):
            p.name = names.product_name(p.sku)
            n += 1
    taken = set(db.scalars(select(Category.name)))
    for c in db.scalars(select(Category)):
        new = names.category_name(c.name.removeprefix("Группа "))
        if c.name.startswith("Группа ") and new != c.name and new not in taken:
            c.name = new
            n += 1
    for s in db.scalars(select(Store)):
        if s.name.startswith(f"Магазин {s.code}") and s.code in names.STORES:
            s.name = names.store_name(s.code)
            n += 1
    if n:
        set_setting(db, "dataset", {**ds, "note": names.NOTE})
        db.commit()
        log.info("Условные названия присвоены: %s", n)
    return n


def ensure_forecast(db: Session, horizon: int = 30) -> ForecastRequest | None:
    """Первый прогноз по всей сети: от него считаются обзор, закупки и «Что если».

    Без него после первого запуска эти страницы были бы пустыми. Если прогноз по сети уже есть, ничего не делает."""
    from .services.analytics import network_forecast
    from .services.forecasting import run_forecast
    if not settings.seed_demo or not db.scalar(select(MLModel.id).where(MLModel.is_active)) or network_forecast(db):
        return None
    req = ForecastRequest(horizon_days=horizon, status="new")
    db.add(req)
    db.commit()
    run_forecast(db, req)
    if req.status != "done":
        log.warning("Первый прогноз не построен: %s", req.message)
        for child in (ForecastResult, Recommendation):
            db.execute(delete(child).where(child.request_id == req.id))
        db.delete(req)
        db.commit()
        return None
    log.info("Первый прогноз по сети готов: %s", req.message)
    return req


def seed(db: Session) -> None:
    ensure_roles(db)
    if not settings.seed_demo:
        if not db.scalar(select(func.count(User.id))):
            role = db.scalar(select(Role).where(Role.code == "admin"))
            db.add(User(username="admin", password_hash=hash_password("admin123"), role_id=role.id,
                        full_name="Администратор"))
            db.commit()
        return
    if not db.scalar(select(func.count(User.id))):
        roles = {r.code: r.id for r in db.scalars(select(Role))}
        for username, pwd, role, name in DEMO_USERS:
            db.add(User(username=username, password_hash=hash_password(pwd), role_id=roles[role], full_name=name,
                        email=f"{username}@demandai.local"))
        db.commit()
    if db.scalar(select(func.count(Sale.id))):
        return
    sample, meta = dataset_source()
    if not any((sample / f).exists() for f in ("sales.csv", "sales.csv.gz")):
        log.warning("Нет файлов примера в %s – запустите scripts/generate_sample_data.py", sample)
        return
    log.info("Загрузка набора «%s» из %s ...", meta["name"], sample)
    set_setting(db, "dataset", meta)
    for name, dtype in (("stores.csv", "stores"), ("products.csv", "products"),
                        ("external_factors.csv", "external"), ("sales.csv", "sales"),
                        ("sales.csv.gz", "sales")):
        path = sample / name
        if path.exists():
            res = import_dataframe(db, read_table(path.read_bytes(), name), dtype)
            log.info("  %s: %s строк", name, res.rows_loaded)
    refresh_external_factors(db, fetch_weather=False)
    if settings.train_on_seed:
        from .ml.registry import start_training
        # обучаем все три алгоритма; активной становится модель с наименьшей WAPE
        for algo in settings.seed_algorithms:
            log.info("Обучение стартовой модели %s ...", algo)
            start_training(db, algo, None, trigger="manual", user_id=None, activate_if_better=True,
                           background=False)
