from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Notification, User
from ..security import create_access_token, get_current_user, hash_password, verify_password
from ..services.audit import audit, send_email

router = APIRouter(prefix="/api/v1", tags=["Аутентификация и профиль"])


class LoginIn(BaseModel):
    username: str
    password: str


class ProfileIn(BaseModel):
    full_name: str | None = None
    email: str | None = None


class PasswordIn(BaseModel):
    old_password: str
    new_password: str


class ForgotIn(BaseModel):
    username: str


class ResetIn(BaseModel):
    token: str
    new_password: str


def user_out(u: User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "email": u.email,
            "role": u.role.code, "role_name": u.role.name, "is_active": u.is_active,
            "created_at": u.created_at}


def _login(db: Session, username: str, password: str) -> dict:
    user = db.scalar(select(User).where(User.username == username))
    if not user or not verify_password(password, user.password_hash):
        audit(db, None, "auth.failed", f"Неудачный вход: {username}", level="error")
        raise HTTPException(401, "Неверный логин или пароль")
    if not user.is_active:
        raise HTTPException(403, "Учётная запись заблокирована")
    audit(db, user, "auth.login")
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": user_out(user)}


@router.post("/auth/login", summary="Аутентификация, получение JWT-токена")
def login(body: LoginIn, db: Session = Depends(get_db)):
    return _login(db, body.username, body.password)


@router.post("/auth/token", include_in_schema=False)
def token(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    return _login(db, form.username, form.password)


@router.post("/auth/logout", summary="Выход из системы")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    audit(db, user, "auth.logout")
    return {"ok": True}


@router.get("/auth/me", summary="Профиль текущего пользователя")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.patch("/auth/me", summary="Редактирование профиля")
def update_me(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    u = db.get(User, user.id)
    if body.full_name is not None:
        u.full_name = body.full_name
    if body.email is not None:
        u.email = body.email
    db.commit()
    audit(db, u, "profile.update")
    return user_out(u)


@router.post("/auth/change-password", summary="Смена пароля")
def change_password(body: PasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    u = db.get(User, user.id)
    if not verify_password(body.old_password, u.password_hash):
        raise HTTPException(400, "Текущий пароль указан неверно")
    if len(body.new_password) < 6:
        raise HTTPException(400, "Пароль должен быть не короче 6 символов")
    u.password_hash = hash_password(body.new_password)
    db.commit()
    audit(db, u, "auth.password_changed")
    return {"ok": True}


@router.post("/auth/forgot", summary="Восстановление пароля по электронной почте")
def forgot(body: ForgotIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.username == body.username))
    dev_token = None
    if u:
        u.reset_token = secrets.token_urlsafe(24)
        db.commit()
        sent = send_email(u.email, "DemandAI: восстановление пароля",
                          f"Код для сброса пароля: {u.reset_token}")
        audit(db, u, "auth.reset_requested")
        if not sent:
            dev_token = u.reset_token  # SMTP не настроен – показываем код (учебный режим)
    return {"ok": True, "message": "Если пользователь существует, на его почту отправлен код",
            "dev_token": dev_token}


@router.post("/auth/reset", summary="Установка нового пароля по коду")
def reset(body: ResetIn, db: Session = Depends(get_db)):
    u = db.scalar(select(User).where(User.reset_token == body.token))
    if not u or len(body.new_password) < 6:
        raise HTTPException(400, "Неверный код или слишком короткий пароль")
    u.password_hash, u.reset_token = hash_password(body.new_password), None
    db.commit()
    audit(db, u, "auth.password_reset")
    return {"ok": True}


@router.get("/notifications", tags=["Уведомления"], summary="Уведомления пользователя")
def notifications(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = (select(Notification).where(or_(Notification.user_id == user.id, Notification.role_code == user.role.code))
         .order_by(Notification.created_at.desc()).limit(50))
    return [{"id": n.id, "message": n.message, "is_read": n.is_read, "created_at": n.created_at}
            for n in db.scalars(q)]


@router.post("/notifications/{nid}/read", tags=["Уведомления"])
def mark_read(nid: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = db.get(Notification, nid)
    if n and (n.user_id == user.id or n.role_code == user.role.code):
        n.is_read = True
        db.commit()
    return {"ok": True}
