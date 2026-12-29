from dataclasses import dataclass, field
from datetime import date, time, timedelta

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from src.models.booking import Booking, BookingStatus
from src.models.user import User
from src.services import campus_clock
from src.services.common import ServiceError

BAD_PERIOD = "La date de début de la période doit précéder sa date de fin."


@dataclass
class BookingFilters:
    date_from: date | None = None
    date_to: date | None = None
    room_id: int | None = None
    holder: str | None = None
    statuses: list[BookingStatus] = field(default_factory=list)


@dataclass
class BookingPage:
    items: list[Booking]
    total: int


def filtered(filters: BookingFilters) -> Select[tuple[Booking]]:
    if filters.date_from and filters.date_to and filters.date_from > filters.date_to:
        raise ServiceError(422, BAD_PERIOD)
    statement = select(Booking).join(User, User.id == Booking.holder_id)
    if filters.date_from:
        statement = statement.where(Booking.start_at >= campus_clock.at(filters.date_from, time(0)))
    if filters.date_to:
        day_after = filters.date_to + timedelta(days=1)
        statement = statement.where(Booking.start_at < campus_clock.at(day_after, time(0)))
    if filters.room_id:
        statement = statement.where(Booking.room_id == filters.room_id)
    if filters.holder and filters.holder.strip():
        pattern = f"%{filters.holder.strip()}%"
        statement = statement.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))
    if filters.statuses:
        statement = statement.where(Booking.status.in_(filters.statuses))
    return statement


def ordered(statement: Select[tuple[Booking]]) -> Select[tuple[Booking]]:
    return statement.options(selectinload(Booking.room), selectinload(Booking.holder)).order_by(
        Booking.start_at, Booking.room_id, Booking.id
    )


def search(db: Session, filters: BookingFilters, page: int, page_size: int) -> BookingPage:
    statement = filtered(filters)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    items = db.scalars(ordered(statement).offset((page - 1) * page_size).limit(page_size))
    return BookingPage(items=list(items), total=total)
