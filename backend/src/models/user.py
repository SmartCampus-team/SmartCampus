import enum
from datetime import datetime
from sqlalchemy import Boolean, DateTime, Enum, Integer, LargeBinary, String, func, true
from sqlalchemy.orm import Mapped, mapped_column
from src.database import Base


class Role(enum.StrEnum):
    ETUDIANT = "etudiant"
    ENSEIGNANT = "enseignant"
    GESTIONNAIRE = "gestionnaire"
    SCOLARITE = "scolarite"
    ADMINISTRATEUR = "administrateur"


class NotificationChannel(enum.StrEnum):

    LES_DEUX = "les_deux"
    EMAIL = "email"
    APPLICATION = "application"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(150))
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            name="user_role",
            native_enum=False,
            length=20,
            values_callable=lambda roles: [r.value for r in roles],
        )
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    password_hash: Mapped[str] = mapped_column(String(255))
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    phone: Mapped[str | None] = mapped_column(String(20))
    notification_channel: Mapped[NotificationChannel] = mapped_column(
        Enum(
            NotificationChannel,
            name="notification_channel",
            native_enum=False,
            length=20,
            values_callable=lambda channels: [c.value for c in channels],
        ),
        default=NotificationChannel.LES_DEUX,
        server_default=NotificationChannel.LES_DEUX.value,
    )
    booking_suspended_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    photo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    photo_type: Mapped[str | None] = mapped_column(String(20))
