"""Направления бизнеса: у каждого свой набор данных, магазины, товары, модели и прогнозы.

Наборы относятся к разным странам и годам, поэтому складывать их в один ряд нельзя. Таблицы общие, но каждая строка
помечена направлением, а все запросы ORM автоматически ограничены текущим направлением (см. db.py). Текущее направление
задаёт заголовок запроса X-Sector или параметр ?sector=, в фоновых задачах – use_sector()."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

DEFAULT = "food"
# код → название, папка с выборкой в sample_data, значок в интерфейсе
SECTORS: dict[str, dict] = {
    "food": {"name": "Продукты", "folder": "kaggle", "icon": "cart"},
    "appliances": {"name": "Бытовая техника", "folder": "appliances", "icon": "plug"},
    "digital": {"name": "Цифровая техника", "folder": "digital", "icon": "phone"},
    "beauty": {"name": "Косметика", "folder": "beauty", "icon": "drop"},
}

_current: ContextVar[str] = ContextVar("sector", default=DEFAULT)


def current_sector() -> str:
    return _current.get()


def sector_name(code: str | None = None) -> str:
    code = code or current_sector()
    return SECTORS.get(code, {}).get("name", code)


@contextmanager
def use_sector(code: str):
    if code not in SECTORS:
        raise ValueError(f"Неизвестное направление: {code}. Доступны: {', '.join(SECTORS)}")
    token = _current.set(code)
    try:
        yield code
    finally:
        _current.reset(token)


class SectorMiddleware:
    """Берёт направление из заголовка X-Sector или параметра sector. Без них работает направление по умолчанию."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        from urllib.parse import parse_qs
        code = dict(scope["headers"]).get(b"x-sector", b"").decode("latin-1").strip()
        if not code:
            code = parse_qs(scope.get("query_string", b"").decode("latin-1")).get("sector", [""])[0]
        code = code or DEFAULT
        if code not in SECTORS:
            from starlette.responses import JSONResponse
            return await JSONResponse({"detail": f"Неизвестное направление. Доступны: {', '.join(SECTORS)}"},
                                      status_code=400)(scope, receive, send)
        with use_sector(code):
            await self.app(scope, receive, send)
