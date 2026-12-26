from dataclasses import dataclass
from datetime import date, time, timedelta

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from src.models.incident import Incident, IncidentCategory, IncidentComment, IncidentStatus
from src.models.room import Room
from src.services import campus_clock
from src.services.common import ServiceError

BAD_PERIOD = "La date de début de la période doit précéder sa date de fin."


@dataclass
class IncidentFilters:
    room_id: int | None = None
    category: IncidentCategory | None = None
    status: IncidentStatus | None = None
    date_from: date | None = None
    date_to: date | None = None


@dataclass
class RoomIncidents:
    room: Room
    total: int
    unresolved: int


@dataclass
class IncidentHistory:
    items: list[Incident]
    total: int
    rooms: list[RoomIncidents]


def apply_filters(statement: Select, filters: IncidentFilters) -> Select:
    if filters.date_from and filters.date_to and filters.date_from > filters.date_to:
        raise ServiceError(422, BAD_PERIOD)
    if filters.room_id:
        statement = statement.where(Incident.room_id == filters.room_id)
    if filters.category:
        statement = statement.where(Incident.category == filters.category)
    if filters.status:
        statement = statement.where(Incident.status == filters.status)
    if filters.date_from:
        statement = statement.where(Incident.created_at >= campus_clock.at(filters.date_from, time(0)))
    if filters.date_to:
        day_after = filters.date_to + timedelta(days=1)
        statement = statement.where(Incident.created_at < campus_clock.at(day_after, time(0)))
    return statement


def by_room(db: Session, filters: IncidentFilters) -> list[RoomIncidents]:
    total = func.count(Incident.id)
    unresolved = func.count(Incident.id).filter(Incident.status != IncidentStatus.RESOLU)
    statement = select(Room, total, unresolved).join(Incident, Incident.room_id == Room.id)
    statement = apply_filters(statement, filters).group_by(Room.id).order_by(total.desc(), Room.code)
    return [RoomIncidents(room=room, total=count, unresolved=left) for room, count, left in db.execute(statement)]


def search(db: Session, filters: IncidentFilters, page: int, page_size: int) -> IncidentHistory:
    rooms = by_room(db, filters)
    items = db.scalars(
        apply_filters(select(Incident), filters)
        .options(
            selectinload(Incident.room),
            selectinload(Incident.reporter),
            selectinload(Incident.assignee),
            selectinload(Incident.comments).selectinload(IncidentComment.author),
        )
        .order_by(Incident.created_at.desc(), Incident.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return IncidentHistory(items=list(items), total=sum(room.total for room in rooms), rooms=rooms)
