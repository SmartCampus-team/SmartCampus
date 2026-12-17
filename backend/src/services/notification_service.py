"""Service commun des notifications (SC-46 : EF-NOTIF-05) : il écrit la notification dans
l'application et envoie l'e-mail. Les tickets SC-47 à SC-54 l'appellent.

L'e-mail part seulement après la validation (commit) de l'action qui le déclenche : une action
annulée n'envoie rien. Si le serveur SMTP est en panne, l'action reste faite, la notification reste
dans l'application et l'échec est journalisé (SC-47).

Le choix du canal (e-mail, application ou les deux, EF-NOTIF-06) arrivera avec SC-33 : en attendant,
les deux canaux servent toujours.
"""

import logging
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import event, func, select, update
from sqlalchemy.orm import Session

from src.config import settings
from src.models.notification import Notification
from src.models.user import User
from src.services import campus_clock, mail_service
from src.services.common import ServiceError

logger = logging.getLogger("smartcampus.notifications")

PENDING_MAILS = "notification_mails"  # clé de session.info : e-mails à envoyer après le commit
NOT_FOUND = "Notification introuvable."
MAIL_FAILED = "Notification « %s » non envoyée par e-mail à %s ; elle reste dans l'application."


@dataclass
class PendingMail:
    to: str
    subject: str
    body: str


def app_url(link: str | None) -> str:
    """Adresse complète d'un écran de l'interface, pour l'e-mail : http://…/#/demandes/12"""
    return f"{settings.frontend_url.rstrip('/')}/#{link or '/'}"


def notify(db: Session, user: User, kind: str, title: str, body: str, link: str | None = None) -> Notification:
    """Ajoute la notification à la transaction en cours et prépare l'e-mail, envoyé après le commit."""
    notification = Notification(user_id=user.id, kind=kind, title=title[:150], body=body, link=link)
    db.add(notification)
    text = f"Bonjour {user.full_name},\n\n{body}\n\nVoir dans SmartCampus : {app_url(link)}\n"
    db.info.setdefault(PENDING_MAILS, []).append(PendingMail(to=user.email, subject=title, body=text))
    return notification


@event.listens_for(Session, "after_commit")
def send_pending_mails(session: Session) -> None:
    """Envoie les e-mails préparés par notify() ; une panne SMTP ne remet pas l'action en cause."""
    for mail in session.info.pop(PENDING_MAILS, []):
        try:
            mail_service.send_mail(mail.to, mail.subject, mail.body)
        except mail_service.MailError:
            logger.error(MAIL_FAILED, mail.subject, mail.to)


@event.listens_for(Session, "after_rollback")
def drop_pending_mails(session: Session) -> None:
    """Action annulée : ses e-mails ne partent pas."""
    session.info.pop(PENDING_MAILS, None)


def list_mine(db: Session, user: User, limit: int = 50) -> list[Notification]:
    """Les notifications de l'utilisateur, et seulement les siennes, la plus récente d'abord."""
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
    """Marque lue une notification de l'utilisateur ; 404 pour celle d'un autre."""
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise ServiceError(404, NOT_FOUND)
    if notification.read_at is None:
        notification.read_at = campus_clock.now()
        db.commit()
    return notification


def mark_all_read(db: Session, user: User, now: datetime | None = None) -> None:
    """« Tout marquer comme lu »."""
    db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=now or campus_clock.now())
    )
    db.commit()
