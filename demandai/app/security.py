"""Аутентификация (JWT), хеширование паролей (bcrypt) и проверка ролей (RBAC) – FR-01."""
from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import ApiKey, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode())
    except ValueError:
        return False


def create_access_token(user: User) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role.code,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_api_key() -> str:
    return "dai_" + secrets.token_urlsafe(32)


class Principal:
    """Текущий субъект запроса: пользователь или внешняя система по API-ключу."""

    def __init__(self, user: User | None = None, api_key: ApiKey | None = None):
        self.user = user
        self.api_key = api_key

    @property
    def role(self) -> str:
        return self.user.role.code if self.user else "system"

    @property
    def id(self) -> int | None:
        return self.user.id if self.user else None

    @property
    def name(self) -> str:
        return self.user.username if self.user else f"api:{self.api_key.name}"


def _user_from_token(token: str, db: Session) -> User:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Недействительный или просроченный токен")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь заблокирован или не найден")
    return user


def get_principal(
    token: str | None = Depends(oauth2_scheme),
    x_api_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Principal:
    if token:
        return Principal(user=_user_from_token(token, db))
    if x_api_key:
        key = db.scalar(select(ApiKey).where(ApiKey.key_hash == hash_api_key(x_api_key), ApiKey.is_active))
        if key:
            return Principal(api_key=key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный API-ключ")
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется аутентификация",
                        headers={"WWW-Authenticate": "Bearer"})


def get_current_user(principal: Principal = Depends(get_principal)) -> User:
    if not principal.user:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Метод доступен только пользователям")
    return principal.user


def require_roles(*roles: str, allow_api_key: bool = False):
    """Зависимость FastAPI: пускает только указанные роли (и, при необходимости, внешние системы)."""

    def checker(principal: Principal = Depends(get_principal)) -> Principal:
        if principal.api_key is not None:
            if allow_api_key:
                return principal
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Метод недоступен по API-ключу")
        if principal.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостаточно прав для этой операции")
        return principal

    return checker
