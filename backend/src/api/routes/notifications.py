"""Centre de notifications (SC-46 : EF-NOTIF-05) : chacun ne lit et ne marque que les siennes."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from src.api.deps import get_current_user
from src.database import get_db
from src.models.notification import Notification
from src.models.user import User
from src.services import notification_service

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

CurrentUser = Annotated[User, Depends(get_current_user)]
Db = Annotated[Session, Depends(get_db)]


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kind: str
    title: str
    body: str
    link: str | None  # écran concerné dans l'interface : /reservations, /demandes/12…
    read_at: datetime | None
    created_at: datetime


class NotificationsOut(BaseModel):
    items: list[NotificationOut]  # la plus récente d'abord
    unread: int


class UnreadOut(BaseModel):
    unread: int


@router.get("", response_model=NotificationsOut)
def list_notifications(
    user: CurrentUser, db: Db, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> NotificationsOut:
    """Mes notifications, les plus récentes en premier, et le nombre de non lues."""
    items = [NotificationOut.model_validate(item) for item in notification_service.list_mine(db, user, limit)]
    return NotificationsOut(items=items, unread=notification_service.unread_count(db, user))


@router.get("/unread-count", response_model=UnreadOut)
def unread_count(user: CurrentUser, db: Db) -> UnreadOut:
    """Le nombre affiché sur l'icône de la barre du haut."""
    return UnreadOut(unread=notification_service.unread_count(db, user))


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, user: CurrentUser, db: Db) -> Notification:
    """Ouvrir une notification la marque lue ; 404 pour la notification d'un autre utilisateur."""
    return notification_service.mark_read(db, user, notification_id)


@router.post("/read-all", response_model=UnreadOut)
def mark_all_read(user: CurrentUser, db: Db) -> UnreadOut:
    """« Tout marquer comme lu »."""
    notification_service.mark_all_read(db, user)
    return UnreadOut(unread=0)
