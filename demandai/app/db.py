from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import String, create_engine, event
from sqlalchemy.orm import (DeclarativeBase, Mapped, ORMExecuteState, Session, mapped_column, sessionmaker,
                            with_loader_criteria)

from .config import settings
from .sectors import DEFAULT, current_sector

_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=_connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class SectorScoped:
    """Примесь для таблиц, строки которых принадлежат одному направлению (продукты, техника, косметика …)."""
    sector: Mapped[str] = mapped_column(String(20), default=current_sector, server_default=DEFAULT, index=True)


@event.listens_for(SessionLocal, "do_orm_execute")
def _only_current_sector(state: ORMExecuteState) -> None:
    """Каждый запрос видит и меняет только строки текущего направления: забыть про фильтр в коде нельзя.

    Чтобы намеренно прочитать все направления: execution_options(all_sectors=True)."""
    if state.is_column_load or state.is_relationship_load or state.execution_options.get("all_sectors"):
        return
    if state.is_select or state.is_update or state.is_delete:
        code = current_sector()
        state.statement = state.statement.options(
            with_loader_criteria(SectorScoped, lambda cls: cls.sector == code, include_aliases=True))


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
