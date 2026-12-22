"""Журнал аудита и уведомления – FR-12."""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import AuditLog, Notification, Role, User

log = logging.getLogger("demandai")


def audit(db: Session, principal_or_user, action: str, details: str = "", level: str = "info") -> None:
    user_id = getattr(principal_or_user, "id", None)
    name = getattr(principal_or_user, "name", None) or getattr(principal_or_user, "username", None)
    db.add(AuditLog(user_id=user_id, username=name, action=action, details=details[:2000], level=level))
    db.commit()


def send_email(to: str | None, subject: str, body: str) -> bool:
    """Отправка письма через SMTP. Если SMTP не настроен, письмо пишется в лог."""
    if not to:
        return False
    if not settings.smtp_host:
        log.info("EMAIL (SMTP не настроен) to=%s subject=%s\n%s", to, subject, body)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.smtp_from, to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as s:
            s.starttls()
            if settings.smtp_user:
                s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("Не удалось отправить письмо: %s", exc)
        return False


def notify(db: Session, message: str, user_id: int | None = None, role_code: str | None = None,
           email: bool = False) -> None:
    db.add(Notification(user_id=user_id, role_code=role_code, message=message))
    db.commit()
    if email:
        q = select(User).join(Role)
        q = q.where(User.id == user_id) if user_id else q.where(Role.code == role_code)
        for u in db.scalars(q):
            send_email(u.email, "DemandAI: уведомление", message)
