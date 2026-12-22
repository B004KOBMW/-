"""Обновление базы, созданной прежними версиями: новые колонки, направления, цены в тенге."""
from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from .config import settings
from .db import Base, SectorScoped
from .sectors import DEFAULT

log = logging.getLogger("demandai")

COLUMNS = {"stores": [("store_type", "VARCHAR(20) DEFAULT 'grocery'")],
           "forecast_requests": [("store_type", "VARCHAR(20)")],
           "ml_models": [("wape_week", "FLOAT"), ("wape_7d", "FLOAT"), ("wape_total", "FLOAT")]}
# до версии 6.0 код товара, код магазина и название категории были уникальны во всей базе, теперь – внутри направления
OLD_UNIQUE = {"categories": "name", "stores": "code", "products": "sku"}


def backup_sqlite(engine: Engine, label: str) -> None:
    """Копия файла базы в data/backups. Для PostgreSQL не делается: там изменения идут одной транзакцией."""
    if engine.dialect.name != "sqlite":
        return
    import sqlite3
    path = settings.backup_dir / f"demandai_{label}_{datetime.now():%Y%m%d_%H%M%S}.db"
    src = engine.raw_connection()
    dst = sqlite3.connect(path)
    try:
        src.driver_connection.backup(dst)
    finally:
        dst.close()
        src.close()
    log.info("Копия базы перед обновлением: %s", path)


def _scoped_tables() -> list[str]:
    return [m.local_table.name for m in Base.registry.mappers if issubclass(m.class_, SectorScoped)]


def migrate(engine: Engine) -> None:
    insp = inspect(engine)
    need = {t: list(cols) for t, cols in COLUMNS.items()}
    for t in _scoped_tables():
        need.setdefault(t, []).append(("sector", f"VARCHAR(20) DEFAULT '{DEFAULT}' NOT NULL"))
    todo = [(t, n, ddl) for t, cols in need.items()
            for have in [{c["name"] for c in insp.get_columns(t)}] for n, ddl in cols if n not in have]
    if not todo:
        return
    if any(n == "sector" for _, n, _ in todo):
        backup_sqlite(engine, "before_6.0")
    with engine.begin() as conn:
        for table, name, ddl in todo:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
            log.info("Миграция: %s.%s добавлена", table, name)
            if name == "sector" and table not in OLD_UNIQUE:
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS ix_{table}_sector ON {table} (sector)"))
        for table, col in OLD_UNIQUE.items():
            if (table, "sector") in {(t, n) for t, n, _ in todo}:
                (_rebuild_sqlite if engine.dialect.name == "sqlite" else _swap_unique)(conn, table, col)


def _rebuild_sqlite(conn, table: str, _col: str) -> None:
    """SQLite не умеет удалять ограничения: таблица создаётся заново по модели, строки переносятся с теми же id."""
    t = Base.metadata.tables[table]
    old = {c["name"] for c in inspect(conn).get_columns(table)}
    cols = ", ".join(c.name for c in t.columns if c.name in old)
    ddl = str(CreateTable(t).compile(dialect=conn.dialect)).replace(f"CREATE TABLE {table}", f"CREATE TABLE new_{table}", 1)
    conn.execute(text(ddl))
    conn.execute(text(f"INSERT INTO new_{table} ({cols}) SELECT {cols} FROM {table}"))
    conn.execute(text(f"DROP TABLE {table}"))
    conn.execute(text(f"ALTER TABLE new_{table} RENAME TO {table}"))
    for ix in t.indexes:
        ix.create(conn)


def _swap_unique(conn, table: str, col: str) -> None:
    insp = inspect(conn)
    for u in insp.get_unique_constraints(table):
        if u["column_names"] == [col]:
            conn.execute(text(f'ALTER TABLE {table} DROP CONSTRAINT "{u["name"]}"'))
    for ix in insp.get_indexes(table):
        if ix["unique"] and ix["column_names"] == [col] and not ix.get("duplicates_constraint"):
            conn.execute(text(f'DROP INDEX "{ix["name"]}"'))
    t = Base.metadata.tables[table]
    for c in t.constraints:
        if c.name and c.name.endswith("_sector"):
            cols = ", ".join(x.name for x in c.columns)
            conn.execute(text(f"ALTER TABLE {table} ADD CONSTRAINT {c.name} UNIQUE ({cols})"))
    have = {ix["name"] for ix in inspect(conn).get_indexes(table)}
    for ix in t.indexes:
        if ix.name not in have:
            ix.create(conn)


def convert_to_tenge(db: Session) -> bool:
    """Пересчитывает в тенге базу с турецким набором, созданную до версии 6.0 (там цены были в лирах).

    Меняются цены товаров, цены и выручка в продажах. Прогнозы и модели считаются в штуках, их это не касается."""
    from .datasets.kaggle import TRY_KZT, tenge_meta
    from .services.settings_store import get_setting, set_setting
    ds = get_setting(db, "dataset")
    if ds.get("code") != "kaggle" or ds.get("currency") != "₺":
        return False
    for table, cols in {"sales": ("price", "revenue"), "products": ("price",)}.items():
        sets = ", ".join(f"{c} = ROUND(CAST({c} * :k AS NUMERIC), 0)" for c in cols)
        db.execute(text(f"UPDATE {table} SET {sets} WHERE sector = :s"), {"k": TRY_KZT, "s": DEFAULT})
    set_setting(db, "dataset", {**ds, **tenge_meta()})      # внутри commit: пересчёт и отметка о нём – одна транзакция
    log.info("Цены и выручка пересчитаны из лир в тенге по курсу %s", TRY_KZT)
    return True
