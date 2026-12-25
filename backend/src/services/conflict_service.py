from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from src.config import settings
from src.models.blocking import Blocking
from src.models.booking import OCCUPYING_STATUSES, Booking
from src.models.room import Room, RoomType
from src.models.user import Role, User
from src.services import booking_service, campus_clock, room_service
from src.services.room_service import RoomFilters

MAX_ROOMS = 4
MAX_SLOTS = 4


@dataclass
class Conflict:
    bookings: list[Booking] = field(default_factory=list)
    blockings: list[Blocking] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)
    slots: list[tuple[datetime, datetime]] = field(default_factory=list)

    @property
    def exists(self) -> bool:
        return bool(self.bookings or self.blockings)


def can_see_holder(viewer: User, booking: Booking) -> bool:
    if booking.holder_id == viewer.id:
        return True
    return viewer.role == Role.ENSEIGNANT and booking.holder.role == Role.ENSEIGNANT


def occupations(
    db: Session, room: Room, start_at: datetime, end_at: datetime, user: User, exclude_id: int | None
) -> tuple[list[Booking], list[Blocking]]:
    bookings = (
        select(Booking)
        .where(
            Booking.room_id == room.id,
            Booking.status.in_(OCCUPYING_STATUSES),
            Booking.start_at < end_at,
            Booking.end_at > start_at,
        )
        .options(selectinload(Booking.holder))
        .order_by(Booking.start_at)
    )
    if exclude_id is not None:
        bookings = bookings.where(or_(Booking.id != exclude_id, Booking.holder_id != user.id))
    blockings = (
        select(Blocking)
        .where(Blocking.room_id == room.id, Blocking.start_at < end_at, Blocking.end_at > start_at)
        .order_by(Blocking.start_at)
    )
    return list(db.scalars(bookings)), list(db.scalars(blockings))


def other_rooms(
    db: Session, user: User, room: Room, day: date, start: time, end: time, participants: int
) -> list[Room]:
    free = room_service.find_available(db, day, start, end, RoomFilters(min_capacity=participants))
    amphitheatre = room.room_type == RoomType.AMPHITHEATRE and user.role == Role.ENSEIGNANT
    if not amphitheatre:
        free = [item for item in free if item.room_type != RoomType.AMPHITHEATRE]
    free = [item for item in free if item.id != room.id]
    free.sort(key=lambda item: (item.room_type != room.room_type, item.building != room.building, item.capacity))
    return free[:MAX_ROOMS]


def other_slots(
    db: Session, user: User, room: Room, start_at: datetime, end_at: datetime, exclude_id: int | None, now: datetime
) -> list[tuple[datetime, datetime]]:
    day = campus_clock.local(start_at).date()
    opening = campus_clock.at(day, campus_clock.opening_time())
    closing = campus_clock.at(day, campus_clock.closing_time())
    bookings, blockings = occupations(db, room, opening, closing, user, exclude_id)
    taken = [(item.start_at, item.end_at) for item in (*bookings, *blockings)]
    duration, step = end_at - start_at, timedelta(minutes=settings.slot_minutes)
    slots = []
    current = opening
    while current + duration <= closing:
        finish = current + duration
        if current > now and all(finish <= busy_start or current >= busy_end for busy_start, busy_end in taken):
            slots.append((current, finish))
        current += step
    closest = sorted(slots, key=lambda slot: (abs(slot[0] - start_at), slot[0]))[:MAX_SLOTS]
    return sorted(closest)


def analyse(
    db: Session,
    user: User,
    room_id: int,
    day: date,
    start: time,
    end: time,
    participants: int,
    exclude_id: int | None = None,
    now: datetime | None = None,
) -> Conflict:
    now = now or campus_clock.now()
    start_at, end_at = booking_service.check_slot(user, day, start, end, now)
    room = room_service.get_room(db, room_id)
    bookings, blockings = occupations(db, room, start_at, end_at, user, exclude_id)
    conflict = Conflict(bookings=bookings, blockings=blockings)
    if conflict.exists:
        conflict.rooms = other_rooms(db, user, room, day, start, end, participants)
        conflict.slots = other_slots(db, user, room, start_at, end_at, exclude_id, now)
    return conflict
