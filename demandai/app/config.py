"""Настройки приложения. Значения берутся из переменных окружения (или файла .env)."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    app_name: str = "DemandAI"
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'data' / 'demandai.db'}")
    secret_key: str = os.getenv("SECRET_KEY", "change-me-in-production-please-32+chars")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = int(os.getenv("ACCESS_TOKEN_MINUTES", "480"))

    data_dir: Path = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
    artifact_dir: Path = data_dir / "models"
    export_dir: Path = data_dir / "exports"
    backup_dir: Path = data_dir / "backups"
    sample_dir: Path = BASE_DIR / "sample_data"

    # Демо-режим: при пустой БД создать пользователей и загрузить пример данных
    seed_demo: bool = _bool("SEED_DEMO", True)
    # Источник данных при первом запуске: kaggle – реальный датасет, demo – синтетический пример
    dataset: str = os.getenv("DATASET", "kaggle").strip().lower()
    dataset_dir: Path = Path(os.getenv("DATASET_DIR", str(BASE_DIR / "sample_data" / "kaggle")))
    # true – остановиться с ошибкой, если Kaggle недоступен (для CI), а не переходить на синтетические данные
    dataset_required: bool = _bool("DATASET_REQUIRED", False)
    # Обучить модели при первом запуске, чтобы прогноз был доступен сразу
    train_on_seed: bool = _bool("TRAIN_ON_SEED", True)
    seed_algorithms: list[str] = [a.strip() for a in os.getenv("SEED_ALGORITHMS", "ensemble,lightgbm,prophet,lstm").split(",")
                                  if a.strip()]

    holiday_country: str = os.getenv("HOLIDAY_COUNTRY", "KZ")
    enable_scheduler: bool = _bool("ENABLE_SCHEDULER", True)

    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: str = os.getenv("SMTP_USER", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from: str = os.getenv("SMTP_FROM", "demandai@example.com")


settings = Settings()
for _d in (settings.data_dir, settings.artifact_dir, settings.export_dir, settings.backup_dir):
    _d.mkdir(parents=True, exist_ok=True)
