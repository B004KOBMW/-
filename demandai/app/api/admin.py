from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ApiKey, AuditLog, Role, User
from ..security import Principal, hash_api_key, hash_password, new_api_key, require_roles
from ..services.audit import audit
from ..services.integrations import health, make_backup
from ..services.settings_store import get_setting, set_setting
from .auth import user_out

router = APIRouter(prefix="/api/v1/admin", tags=["Администрирование"])
ADMIN = require_roles("admin")


class UserIn(BaseModel):
    username: str
    password: str
    role: str
    full_name: str | None = None
    email: str | None = None


class UserPatch(BaseModel):
    role: str | None = None
    is_active: bool | None = None
    full_name: str | None = None
    email: str | None = None
    password: str | None = None


class ApiKeyIn(BaseModel):
    name: str


class IntegrationsIn(BaseModel):
    erp_url: str = ""
    erp_token: str = ""
    weather_api: str = "open-meteo"
    weather_enabled: bool = False


def _role(db: Session, code: str) -> Role:
    r = db.scalar(select(Role).where(Role.code == code))
    if not r:
        raise HTTPException(400, f"Неизвестная роль: {code}")
    return r


@router.get("/roles")
def roles(p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    return [{"code": r.code, "name": r.name} for r in db.scalars(select(Role))]


@router.get("/users", summary="Список пользователей")
def users(p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    return [user_out(u) for u in db.scalars(select(User).order_by(User.id))]


@router.post("/users", summary="Создание учётной записи")
def create_user(body: UserIn, p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(400, "Логин уже занят")
    if len(body.password) < 6:
        raise HTTPException(400, "Пароль должен быть не короче 6 символов")
    u = User(username=body.username, password_hash=hash_password(body.password), role_id=_role(db, body.role).id,
             full_name=body.full_name, email=body.email)
    db.add(u)
    db.commit()
    db.refresh(u)
    audit(db, p, "admin.user_create", f"{u.username} ({body.role})")
    return user_out(u)


@router.patch("/users/{uid}", summary="Блокировка, смена роли, сброс пароля")
def patch_user(uid: int, body: UserPatch, p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Пользователь не найден")
    if uid == p.id and (body.is_active is False or (body.role and body.role != "admin")):
        raise HTTPException(400, "Нельзя заблокировать себя или снять с себя роль администратора")
    if body.role:
        u.role_id = _role(db, body.role).id
    if body.is_active is not None:
        u.is_active = body.is_active
    if body.full_name is not None:
        u.full_name = body.full_name
    if body.email is not None:
        u.email = body.email
    if body.password:
        u.password_hash = hash_password(body.password)
    db.commit()
    db.refresh(u)
    audit(db, p, "admin.user_update", f"{u.username}: {body.model_dump(exclude_none=True, exclude={'password'})}")
    return user_out(u)


@router.delete("/users/{uid}", summary="Удаление учётной записи")
def delete_user(uid: int, p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Пользователь не найден")
    if uid == p.id:
        raise HTTPException(400, "Нельзя удалить самого себя")
    name = u.username
    for log_row in db.scalars(select(AuditLog).where(AuditLog.user_id == uid)):
        log_row.user_id = None
    db.delete(u)
    try:
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()
        u = db.get(User, uid)
        u.is_active = False
        db.commit()
        audit(db, p, "admin.user_block", f"{name}: есть связанные данные, учётная запись заблокирована")
        return {"ok": True, "blocked_instead": True}
    audit(db, p, "admin.user_delete", name)
    return {"ok": True}


@router.get("/api-keys", summary="Ключи внешних систем (ERP, планировщик)")
def api_keys(p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    return [{"id": k.id, "name": k.name, "prefix": k.prefix, "is_active": k.is_active, "created_at": k.created_at}
            for k in db.scalars(select(ApiKey))]


@router.post("/api-keys")
def create_api_key(body: ApiKeyIn, p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    key = new_api_key()
    db.add(ApiKey(name=body.name, key_hash=hash_api_key(key), prefix=key[:10]))
    db.commit()
    audit(db, p, "admin.api_key_create", body.name)
    return {"name": body.name, "key": key, "message": "Сохраните ключ – он показывается один раз"}


@router.delete("/api-keys/{kid}")
def revoke_api_key(kid: int, p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    k = db.get(ApiKey, kid)
    if k:
        k.is_active = False
        db.commit()
        audit(db, p, "admin.api_key_revoke", k.name)
    return {"ok": True}


@router.get("/audit", summary="Журнал аудита и ошибок")
def audit_log(level: str | None = None, limit: int = 200, p: Principal = Depends(ADMIN),
              db: Session = Depends(get_db)):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(min(limit, 1000))
    if level:
        q = q.where(AuditLog.level == level)
    return [{"id": a.id, "username": a.username, "action": a.action, "details": a.details, "level": a.level,
             "created_at": a.created_at} for a in db.scalars(q)]


@router.get("/integrations", summary="Настройки интеграций")
def get_integrations(p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    cfg = get_setting(db, "integrations")
    cfg["erp_token"] = "***" if cfg.get("erp_token") else ""
    return cfg


@router.put("/integrations")
def put_integrations(body: IntegrationsIn, p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    cfg = body.model_dump()
    if cfg["erp_token"] == "***":
        cfg["erp_token"] = get_setting(db, "integrations").get("erp_token", "")
    set_setting(db, "integrations", cfg)
    audit(db, p, "admin.integrations", f"erp_url={cfg['erp_url']}, weather={cfg['weather_enabled']}")
    return {"ok": True}


@router.get("/health", summary="Мониторинг состояния сервисов")
def get_health(p: Principal = Depends(ADMIN)):
    return health()


@router.post("/backup", summary="Создать резервную копию")
def backup(p: Principal = Depends(ADMIN), db: Session = Depends(get_db)):
    path = make_backup()
    audit(db, p, "admin.backup", path)
    return {"file": Path(path).name}


@router.get("/backup/{name}", summary="Скачать резервную копию")
def download_backup(name: str, p: Principal = Depends(ADMIN)):
    from ..config import settings
    path = (settings.backup_dir / name).resolve()
    if path.parent != settings.backup_dir.resolve() or not path.exists():
        raise HTTPException(404, "Файл не найден")
    return FileResponse(path, filename=name)
