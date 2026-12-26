import enum
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base
from src.models.room import Room
from src.models.user import User


class BookingStatus(enum.StrEnum):
    EN_ATTENTE = "en_attente"
    CONFIRMEE = "confirmee"
    REFUSEE = "refusee"
    ANNULEE = "annulee"
    NON_HONOREE = "non_honoree"
    TERMINEE = "terminee"

OCCUPYING_STATUSES = (BookingStatus.EN_ATTENTE, BookingStatus.CONFIRMEE)

PLANNING_STATUSES = (*OCCUPYING_STATUSES, BookingStatus.TERMINEE)


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("end_at > start_at", name="ck_bookings_end_after_start"),
        CheckConstraint("participants > 0", name="ck_bookings_participants_positive"),
        Index("ix_bookings_room_start", "room_id", "start_at"),
        
        ExcludeConstraint(
            ("room_id", "="),
            (text("tstzrange(start_at, end_at)"), "&&"),
            name="ex_bookings_no_overlap",
            using="gist",
            where=text("status IN ('en_attente', 'confirmee')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    holder_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    purpose: Mapped[str] = mapped_column(String(200))
    participants: Mapped[int] = mapped_column(Integer)
    status: Mapped[BookingStatus] = mapped_column(
        Enum(
            BookingStatus,
            name="booking_status",
            native_enum=False,
            length=20,
            values_callable=lambda items: [item.value for item in items],
        ),
        default=BookingStatus.CONFIRMEE,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(200))
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approval_reason: Mapped[str | None] = mapped_column(String(200))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decision_reason: Mapped[str | None] = mapped_column(String(200))
    series_id: Mapped[str | None] = mapped_column(String(36), index=True)

    room: Mapped[Room] = relationship()
    holder: Mapped[User] = relationship(foreign_keys=[holder_id])
    decided_by: Mapped[User | None] = relationship(foreign_keys=[decided_by_id])
