from datetime import date, datetime, time

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session, selectinload

from src.models.blocking import Blocking
from src.models.booking import OCCUPYING_STATUSES, Booking
from src.models.room import Room, RoomStatus, RoomType
from src.models.user import Role, User
from src.models.waitlist import WaitlistEntry
from src.services import booking_service, campus_clock, notification_service, quota_service, room_service
from src.services.booking_notices import DAYS
from src.services.common import ServiceError

ENTRY_NOT_FOUND = "Inscription introuvable."
SLOT_FREE = "Ce créneau est libre : réservez-le directement."
OWN_BOOKING = "Vous avez déjà une réservation dans cette salle sur ce créneau."
ALREADY_WAITING = "Vous êtes déjà en liste d'attente sur ce créneau."


def when(entry: WaitlistEntry) -> str:
    start, end = campus_clock.local(entry.start_at), campus_clock.local(entry.end_at)
    return f"{DAYS[start.weekday()]} {start:%d/%m/%Y}, {start:%H:%M} – {end:%H:%M}"


def occupying(db: Session, room_id: int, start_at: datetime, end_at: datetime) -> list[Booking]:
    return list(
        db.scalars(
            select(Booking).where(
                Booking.room_id == room_id,
                Booking.status.in_(OCCUPYING_STATUSES),
                Booking.start_at < end_at,
                Booking.end_at > start_at,
            )
        )
    )


def join(db: Session, user: User, room_id: int, day: date, start: time, end: time) -> WaitlistEntry:
    start_at, end_at = room_service.check_slot(day, start, end)
    quota_service.check_horizon(db, user, start_at)
    room = booking_service.lock_room(db, room_id)
    if room.status != RoomStatus.ACTIVE:
        raise ServiceError(409, booking_service.ROOM_OUT_OF_SERVICE.format(code=room.code))
    if room.room_type == RoomType.AMPHITHEATRE and user.role != Role.ENSEIGNANT:
        raise ServiceError(400, booking_service.AMPHITHEATRE)
    bookings = occupying(db, room.id, start_at, end_at)
    if any(booking.holder_id == user.id for booking in bookings):
        raise ServiceError(409, OWN_BOOKING)
    if not bookings:
        booking_service.check_free(db, room, start_at, end_at)
        raise ServiceError(409, SLOT_FREE)
    slot = {"user_id": user.id, "room_id": room.id, "start_at": start_at, "end_at": end_at}
    if db.scalar(select(WaitlistEntry.id).filter_by(**slot)) is not None:
        raise ServiceError(409, ALREADY_WAITING)
    entry = WaitlistEntry(**slot)
    db.add(entry)
    db.commit()
    return entry


def list_mine(db: Session, user: User, now: datetime | None = None) -> list[WaitlistEntry]:
    query = (
        select(WaitlistEntry)
        .where(WaitlistEntry.user_id == user.id, WaitlistEntry.end_at > (now or campus_clock.now()))
        .options(selectinload(WaitlistEntry.room))
        .order_by(WaitlistEntry.start_at, WaitlistEntry.id)
    )
    return list(db.scalars(query))


def leave(db: Session, user: User, entry_id: int) -> None:
    entry = db.get(WaitlistEntry, entry_id)
    if entry is None or entry.user_id != user.id:
        raise ServiceError(404, ENTRY_NOT_FOUND)
    db.delete(entry)
    db.commit()


def forget(db: Session, user: User, room: Room, start_at: datetime, end_at: datetime) -> None:
    db.execute(
        delete(WaitlistEntry).where(
            WaitlistEntry.user_id == user.id,
            WaitlistEntry.room_id == room.id,
            WaitlistEntry.start_at < end_at,
            WaitlistEntry.end_at > start_at,
        )
    )


def slot_freed(db: Session, room: Room, start_at: datetime, end_at: datetime, now: datetime | None = None) -> int:
    now = now or campus_clock.now()
    db.flush()
    if room.status != RoomStatus.ACTIVE:
        return 0
    booked = exists().where(
        Booking.room_id == WaitlistEntry.room_id,
        Booking.status.in_(OCCUPYING_STATUSES),
        Booking.start_at < WaitlistEntry.end_at,
        Booking.end_at > WaitlistEntry.start_at,
        Booking.end_at > now,
    )
    blocked = exists().where(
        Blocking.room_id == WaitlistEntry.room_id,
        Blocking.start_at < WaitlistEntry.end_at,
        Blocking.end_at > WaitlistEntry.start_at,
    )
    waiting = db.scalars(
        select(WaitlistEntry)
        .where(
            WaitlistEntry.room_id == room.id,
            WaitlistEntry.start_at < end_at,
            WaitlistEntry.end_at > start_at,
            WaitlistEntry.end_at > now,
            ~booked,
            ~blocked,
        )
        .options(selectinload(WaitlistEntry.user))
        .order_by(WaitlistEntry.created_at, WaitlistEntry.id)
    ).all()
    for entry in waiting:
        entry.notified_at = now
        started = entry.start_at <= now
        body = (
            f"La salle {room.code} ({room.building}) est de nouveau libre : {when(entry)}.\n"
            + ("Le créneau a déjà commencé : réservez à partir de la prochaine demi-heure.\n" if started else "")
            + "Votre inscription n'est pas une réservation : le premier qui réserve obtient le créneau."
        )
        link = f"/salles/{room.id}?date={campus_clock.local(entry.start_at):%Y-%m-%d}"
        title = f"Créneau libéré : salle {room.code}"
        notification_service.notify(db, entry.user, "waitlist_slot_free", title, body, link)
    return len(waiting)
