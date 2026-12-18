"""Création, modification et archivage des salles par le gestionnaire (SC-20 : EF-ROOM-04).

Une salle n'est jamais supprimée : archivée, elle disparaît de la liste et de la recherche,
mais reste en base avec ses réservations passées. Chaque action écrit une ligne dans AuditLog.

SC-53 (EF-ROOM-07, RG-10) : mise hors service et remise en service. Hors service, la salle disparaît
de la recherche et ne se réserve plus ; ses réservations non terminées passent « Annulée » avec le
motif. Remise en service, elle redevient réservable ; les réservations annulées ne sont pas restaurées.
SC-54 (EF-NOTIF-04) : les titulaires des réservations annulées sont prévenus, avec le motif.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.models.booking import OCCUPYING_STATUSES, Booking, BookingStatus
from src.models.room import Room, RoomStatus, RoomType
from src.models.user import User
from src.services import audit_service, booking_notices, booking_service, campus_clock
from src.services.common import ServiceError
from src.services.room_service import get_room

CODE_TAKEN = "Une salle porte déjà le code {code}."
ROOM_ARCHIVED = "Cette salle est archivée : elle ne peut plus être modifiée."
ALREADY_ARCHIVED = "Cette salle est déjà archivée."
ALREADY_OUT = "La salle {code} est déjà hors service."
ALREADY_IN = "La salle {code} est déjà en service."


@dataclass
class RoomChanges:
    """Champs à enregistrer ; None = inchangé (modification)."""

    code: str | None = None
    building: str | None = None
    room_type: RoomType | None = None
    capacity: int | None = None
    description: str | None = None


def normalize_code(code: str) -> str:
    return code.strip().upper()


def _check_code_free(db: Session, code: str, room_id: int | None = None) -> None:
    statement = select(Room.id).where(func.upper(Room.code) == code)
    if room_id is not None:
        statement = statement.where(Room.id != room_id)
    if db.scalar(statement) is not None:
        raise ServiceError(409, CODE_TAKEN.format(code=code))


def create_room(
    db: Session,
    code: str,
    building: str,
    room_type: RoomType,
    capacity: int,
    description: str | None,
    actor: User,
    ip: str | None,
) -> Room:
    code = normalize_code(code)
    _check_code_free(db, code)
    room = Room(
        code=code,
        building=building.strip(),
        room_type=room_type,
        capacity=capacity,
        description=(description or "").strip() or None,
        status=RoomStatus.ACTIVE,
    )
    db.add(room)
    audit_service.record(db, "ROOM_CREATED", actor=actor, target=code, ip=ip)
    db.commit()
    return room


def update_room(db: Session, room_id: int, changes: RoomChanges, actor: User, ip: str | None) -> Room:
    room = get_room(db, room_id, include_archived=True)
    if room.status == RoomStatus.ARCHIVEE:
        raise ServiceError(409, ROOM_ARCHIVED)
    if changes.code is not None:
        code = normalize_code(changes.code)
        _check_code_free(db, code, room.id)
        room.code = code
    if changes.building is not None:
        room.building = changes.building.strip()
    if changes.room_type is not None:
        room.room_type = changes.room_type
    if changes.capacity is not None:
        room.capacity = changes.capacity
    if changes.description is not None:
        room.description = changes.description.strip() or None
    audit_service.record(db, "ROOM_UPDATED", actor=actor, target=room.code, ip=ip)
    db.commit()
    return room


def archive_room(db: Session, room_id: int, actor: User, ip: str | None) -> Room:
    room = get_room(db, room_id, include_archived=True)
    if room.status == RoomStatus.ARCHIVEE:
        raise ServiceError(409, ALREADY_ARCHIVED)
    room.status = RoomStatus.ARCHIVEE
    audit_service.record(db, "ROOM_ARCHIVED", actor=actor, target=room.code, ip=ip)
    db.commit()
    return room


@dataclass
class OutOfService:
    room: Room
    cancelled: list[Booking]  # réservations annulées par la mise hors service


def set_out_of_service(
    db: Session, room_id: int, reason: str, actor: User, ip: str | None, now: datetime | None = None
) -> OutOfService:
    """Met la salle hors service et annule ses réservations non terminées ; tout est journalisé."""
    now = now or campus_clock.now()
    room = booking_service.lock_room(db, room_id)  # 404 si inconnue ou archivée
    if room.status == RoomStatus.HORS_SERVICE:
        raise ServiceError(409, ALREADY_OUT.format(code=room.code))
    reason = reason.strip()
    room.status = RoomStatus.HORS_SERVICE
    room.status_reason = reason
    cancelled = list(
        db.scalars(
            select(Booking)
            .where(Booking.room_id == room.id, Booking.status.in_(OCCUPYING_STATUSES), Booking.end_at > now)
            .order_by(Booking.start_at)
        )
    )
    for booking in cancelled:
        booking.status = BookingStatus.ANNULEE
        booking.cancelled_at = now
        booking.cancel_reason = f"Salle hors service : {reason}"[:200]
        target = f"réservation {booking.id} : {booking_service.describe(booking)} (hors service)"
        audit_service.record(db, "BOOKING_CANCELLED", actor=actor, target=target, ip=ip)
        booking_notices.cancelled_by_room(db, booking, "mise hors service", reason)
    plural = "s" if len(cancelled) > 1 else ""
    target = f"{room.code} : {reason} ; {len(cancelled)} réservation{plural} annulée{plural}"
    audit_service.record(db, "ROOM_OUT_OF_SERVICE", actor=actor, target=target[:255], ip=ip)
    db.commit()
    return OutOfService(room=room, cancelled=cancelled)


def set_back_in_service(db: Session, room_id: int, actor: User, ip: str | None) -> Room:
    """La salle redevient réservable ; les réservations annulées ne sont pas restaurées."""
    room = booking_service.lock_room(db, room_id)
    if room.status == RoomStatus.ACTIVE:
        raise ServiceError(409, ALREADY_IN.format(code=room.code))
    room.status = RoomStatus.ACTIVE
    room.status_reason = None
    audit_service.record(db, "ROOM_BACK_IN_SERVICE", actor=actor, target=room.code, ip=ip)
    db.commit()
    return room
