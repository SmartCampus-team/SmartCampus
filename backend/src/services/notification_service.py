import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import event, func, select, update
from sqlalchemy.orm import Session

from src.config import settings
from src.database import SessionLocal
from src.models.notification import Notification
from src.models.user import NotificationChannel, User
from src.services import campus_clock, mail_service
from src.services.common import ServiceError

logger = logging.getLogger("smartcampus.notifications")

PENDING_MAILS = "notification_mails" 
NOT_FOUND = "Notification introuvable."
MAIL_FAILED = "Notification « %s » non envoyée par e-mail à %s ; elle est gardée dans l'application."


@dataclass
class PendingMail:
    to: str
    subject: str
    body: str
    fallback: dict[str, object] | None = None


def app_url(link: str | None) -> str:
    return f"{settings.frontend_url.rstrip('/')}/#{link or '/'}"


def notify(
    db: Session, user: User, kind: str, title: str, body: str, link: str | None = None
) -> Notification | None:
    fields = {"user_id": user.id, "kind": kind, "title": title[:150], "body": body, "link": link}
    in_app = user.notification_channel != NotificationChannel.EMAIL
    by_mail = user.notification_channel != NotificationChannel.APPLICATION
    notification = Notification(**fields) if in_app else None
    if notification is not None:
        db.add(notification)
    if by_mail:
        text = f"Bonjour {user.full_name},\n\n{body}\n\nVoir dans SmartCampus : {app_url(link)}\n"
        mail = PendingMail(to=user.email, subject=title, body=text, fallback=None if in_app else fields)
        db.info.setdefault(PENDING_MAILS, []).append(mail)
    return notification


def keep_in_app(fields: dict[str, object]) -> None:
    with SessionLocal() as db:
        db.add(Notification(**fields))
        db.commit()


@event.listens_for(Session, "after_commit")
def send_pending_mails(session: Session) -> None:
    for mail in session.info.pop(PENDING_MAILS, []):
        try:
            mail_service.send_mail(mail.to, mail.subject, mail.body)
        except mail_service.MailError:
            logger.error(MAIL_FAILED, mail.subject, mail.to)
            if mail.fallback is not None:
                keep_in_app(mail.fallback)


@event.listens_for(Session, "after_rollback")
def drop_pending_mails(session: Session) -> None:
    session.info.pop(PENDING_MAILS, None)


def list_mine(db: Session, user: User, limit: int = 50) -> list[Notification]:
    query = (
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
    )
    return list(db.scalars(query))


def unread_count(db: Session, user: User) -> int:
    query = select(func.count()).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    return db.scalar(query) or 0


def mark_read(db: Session, user: User, notification_id: int) -> Notification:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise ServiceError(404, NOT_FOUND)
    if notification.read_at is None:
        notification.read_at = campus_clock.now()
        db.commit()
    return notification


def mark_all_read(db: Session, user: User, now: datetime | None = None) -> None:
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=now or campus_clock.now())
    )
    db.commit()
