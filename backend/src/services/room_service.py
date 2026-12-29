from dataclasses import dataclass, field
from datetime import date, datetime, time
from sqlalchemy import Select, and_, exists, or_, select
from sqlalchemy.orm import Session
from src.config import settings
from src.models.blocking import Blocking
from src.models.booking import OCCUPYING_STATUSES, Booking
from src.models.equipment import Equipment
from src.models.room import Room, RoomStatus, RoomType
from src.services import campus_clock
from src.services.common import ServiceError

ROOM_NOT_FOUND = "Salle introuvable."
CLOSED_DAY = "Le campus est fermé le dimanche : choisissez un jour du lundi au samedi."
SLOT_STEP = "Les créneaux vont par pas de {step} min (par exemple 10:00 ou 10:30)."
OPENING_HOURS = "Les créneaux vont de {opening:%H:%M} à {closing:%H:%M}."
END_BEFORE_START = "L'heure de fin doit être après l'heure de début."
SLOT_PASSED = "Ce créneau est déjà passé : choisissez un créneau à venir."


@dataclass
class RoomFilters:

    query: str | None = None  
    building: str | None = None
    room_type: RoomType | None = None
    min_capacity: int | None = None 
    equipment_ids: list[int] = field(default_factory=list)


def apply_filters(statement: Select[tuple[Room]], filters: RoomFilters) -> Select[tuple[Room]]:
    if filters.query and filters.query.strip():
        pattern = f"%{filters.query.strip()}%"
        statement = statement.where(or_(Room.code.ilike(pattern), Room.building.ilike(pattern)))
    if filters.building:
        statement = statement.where(Room.building == filters.building)
    if filters.room_type:
        statement = statement.where(Room.room_type == filters.room_type)
    if filters.min_capacity:
        statement = statement.where(Room.capacity >= filters.min_capacity)
    for equipment_id in filters.equipment_ids:
        statement = statement.where(Room.equipment.any(Equipment.id == equipment_id))
    return statement


def list_rooms(db: Session, include_archived: bool = False, filters: RoomFilters | None = None) -> list[Room]:
    statement = select(Room)
    if not include_archived:
        statement = statement.where(Room.status != RoomStatus.ARCHIVEE)
    if filters is not None:
        statement = apply_filters(statement, filters)
    return list(db.scalars(statement.order_by(Room.building, Room.code)))


def get_room(db: Session, room_id: int, include_archived: bool = False) -> Room:
    room = db.get(Room, room_id)
    if room is None or (room.status == RoomStatus.ARCHIVEE and not include_archived):
        raise ServiceError(404, ROOM_NOT_FOUND)
    return room


def check_slot(day: date, start: time, end: time, now: datetime | None = None) -> tuple[datetime, datetime]:
    if not campus_clock.is_open_day(day):
        raise ServiceError(400, CLOSED_DAY)
    for moment in (start, end):
        if moment.second or moment.microsecond or moment.minute % settings.slot_minutes:
            raise ServiceError(400, SLOT_STEP.format(step=settings.slot_minutes))
    opening, closing = campus_clock.opening_time(), campus_clock.closing_time()
    if start < opening or end > closing:
        raise ServiceError(400, OPENING_HOURS.format(opening=opening, closing=closing))
    if end <= start:
        raise ServiceError(400, END_BEFORE_START)

    start_at, end_at = campus_clock.at(day, start), campus_clock.at(day, end)
    if end_at <= (now or campus_clock.now()):
        raise ServiceError(400, SLOT_PASSED)
    return start_at, end_at


def find_available(db: Session, day: date, start: time, end: time, filters: RoomFilters) -> list[Room]:

    start_at, end_at = check_slot(day, start, end)
    booked = exists().where(
        and_(
            Booking.room_id == Room.id,
            Booking.status.in_(OCCUPYING_STATUSES),
            Booking.start_at < end_at,
            Booking.end_at > start_at,
        )
    )
    blocked = exists().where(
        and_(Blocking.room_id == Room.id, Blocking.start_at < end_at, Blocking.end_at > start_at)
    )
    statement = select(Room).where(Room.status == RoomStatus.ACTIVE, ~booked, ~blocked)
    statement = apply_filters(statement, filters).order_by(Room.capacity, Room.code)
    return list(db.scalars(statement))
