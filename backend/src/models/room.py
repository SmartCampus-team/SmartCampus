import enum
from datetime import datetime
from sqlalchemy import CheckConstraint, DateTime, Enum, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from src.database import Base
from src.models.equipment import Equipment, room_equipment


class RoomType(enum.StrEnum):
    AMPHITHEATRE = "amphitheatre"
    SALLE_COURS = "salle_cours"
    SALLE_TD = "salle_td"
    SALLE_TP = "salle_tp"
    SALLE_TRAVAIL = "salle_travail"


class RoomStatus(enum.StrEnum):
    ACTIVE = "active"
    HORS_SERVICE = "hors_service"
    ARCHIVEE = "archivee"

def _values(items: type[enum.StrEnum]) -> list[str]:
    return [item.value for item in items]


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (CheckConstraint("capacity > 0", name="ck_rooms_capacity_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    building: Mapped[str] = mapped_column(String(80))
    room_type: Mapped[RoomType] = mapped_column(
        Enum(RoomType, name="room_type", native_enum=False, length=20, values_callable=_values)
    )
    capacity: Mapped[int] = mapped_column(Integer)
    status: Mapped[RoomStatus] = mapped_column(
        Enum(RoomStatus, name="room_status", native_enum=False, length=20, values_callable=_values),
        default=RoomStatus.ACTIVE,
        server_default=RoomStatus.ACTIVE.value,
    )
    description: Mapped[str | None] = mapped_column(Text)
    status_reason: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    equipment: Mapped[list[Equipment]] = relationship(
        secondary=room_equipment, lazy="selectin", order_by=Equipment.label
    )
