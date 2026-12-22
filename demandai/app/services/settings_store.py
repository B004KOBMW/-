from __future__ import annotations

import copy

from sqlalchemy.orm import Session

from ..models import Setting
from ..sectors import DEFAULT, current_sector

DEFAULTS: dict = {
    # Настройка признаков модели (FR-04, раздел 4.2.3)
    "features": {
        "lags": [7, 14, 21, 28],
        "rolling_windows": [7, 28],
        "calendar": True,
        "holidays": True,
        "promo": True,
        "price": True,
        "weather": True,
    },
    # Расписание автоматического переобучения (FR-10): не реже раза в неделю
    "retrain_schedule": {"enabled": True, "day_of_week": "sun", "hour": 2, "minute": 0,
                          "algorithms": ["ensemble"]},
    # Параметры рекомендаций по закупкам (FR-07)
    "replenishment": {"service_level": 0.95, "default_lead_time": 2},
    # Сведения о загруженном наборе данных: источник, лицензия, валюта, страна праздников
    "dataset": {"code": "", "name": "", "url": "", "license": "", "currency": "₸", "currency_note": "", "country": "",
                "synthetic": False, "gaps_unknown": False, "note": ""},
    # Интеграции (FR-11)
    "integrations": {"erp_url": "", "erp_token": "", "weather_api": "open-meteo",
                     "weather_enabled": False},
}


PER_SECTOR = {"dataset"}      # остальные настройки общие для всех направлений


def _row_key(key: str) -> str:
    return f"{key}:{current_sector()}" if key in PER_SECTOR and current_sector() != DEFAULT else key


def get_setting(db: Session, key: str):
    row = db.get(Setting, _row_key(key))
    default = copy.deepcopy(DEFAULTS.get(key))
    if row is None:
        return default
    if isinstance(default, dict) and isinstance(row.value, dict):
        default.update(row.value)
        return default
    return row.value


def set_setting(db: Session, key: str, value) -> None:
    row = db.get(Setting, _row_key(key))
    if row is None:
        db.add(Setting(key=_row_key(key), value=value))
    else:
        row.value = value
    db.commit()
