"""Table notifications : le centre de notifications de l'application (SC-46 : EF-NOTIF-05).

Chaque notification appartient à un seul utilisateur ; l'API ne renvoie jamais celles des autres.
Elles sont écrites par notification_service, qui envoie aussi l'e-mail (SC-47 à SC-54).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Origine : booking_created, request_status… (sert aux tests et à l'icône de l'écran)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(Text)
    # Adresse de l'écran concerné dans l'interface : /reservations, /demandes/12…
    link: Mapped[str | None] = mapped_column(String(255))
    # Lue quand l'utilisateur l'ouvre, ou avec « Tout marquer comme lu »
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
