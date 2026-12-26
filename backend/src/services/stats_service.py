from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from src.config import settings
from src.models.admin_request import AdminRequest, RequestStatus, RequestType
from src.models.booking import Booking, BookingStatus
from src.models.room import Room, RoomStatus
from src.models.user import User
from src.services import campus_clock, late_request_service
from src.services.request_service import RequestFilters, apply_filters
from src.services.common import ServiceError

OCCUPIED = (BookingStatus.CONFIRMEE, BookingStatus.TERMINEE)
OPEN_DAYS_PER_WEEK = 6
MAX_WEEKS = 26
NO_SHOW_EMPTY = "Aucune réservation commencée sur la période."
UNKNOWN_BUILDING = "Bâtiment inconnu : « {building} »."


def hours_per_room_week() -> int:
    return (settings.closing_hour - settings.opening_hour) * OPEN_DAYS_PER_WEEK

def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def rate(booked: float, available: float) -> float:
    return round(booked / available, 4) if available else 0.0


@dataclass
class RoomOccupation:
    room: Room
    weeks: list[float] = field(default_factory=list)  
    bookings: int = 0

    @property
    def booked_hours(self) -> float:
        return round(sum(self.weeks), 2)


@dataclass
class Occupation:
    weeks: list[date]  
    rooms: list[RoomOccupation] 
    buildings: list[str]  
    building: str | None
    started: int
    no_shows: int


def occupation(db: Session, start: date | None = None, weeks: int = 4, building: str | None = None) -> Occupation:

    all_buildings = sorted(set(db.scalars(select(Room.building).where(Room.status != RoomStatus.ARCHIVEE))))
    if building and building not in all_buildings:
        raise ServiceError(422, UNKNOWN_BUILDING.format(building=building))
    first = monday(start) if start else monday(campus_clock.today()) - timedelta(weeks=weeks - 1)
    week_list = [first + timedelta(weeks=index) for index in range(weeks)]

    rooms_query = select(Room).where(Room.status != RoomStatus.ARCHIVEE)
    if building:
        rooms_query = rooms_query.where(Room.building == building)
    rooms = {room.id: RoomOccupation(room, [0.0] * weeks) for room in db.scalars(rooms_query)}

    local_start = func.timezone(settings.campus_timezone, Booking.start_at) 
    week = func.date(func.date_trunc("week", local_start)) 
    hours = func.sum(func.extract("epoch", Booking.end_at - Booking.start_at)) / 3600
    grouped = (
        select(Booking.room_id, week, hours, func.count())
        .where(
            Booking.status.in_(OCCUPIED),
            Booking.room_id.in_(list(rooms)),
            Booking.start_at >= campus_clock.at(first, time(0)),
            Booking.start_at < campus_clock.at(first + timedelta(weeks=weeks), time(0)),
        )
        .group_by(Booking.room_id, week)
    )
    for room_id, monday_of_week, booked, count in db.execute(grouped):
        item = rooms[room_id]
        item.weeks[week_list.index(monday_of_week)] = round(float(booked), 2)
        item.bookings += count

    presence = select(func.count(), func.count().filter(Booking.status == BookingStatus.NON_HONOREE)).where(
        Booking.status.in_((*OCCUPIED, BookingStatus.NON_HONOREE)),
        Booking.room_id.in_(list(rooms)),
        Booking.start_at >= campus_clock.at(first, time(0)),
        Booking.start_at < campus_clock.at(first + timedelta(weeks=weeks), time(0)),
        or_(Booking.status != BookingStatus.CONFIRMEE, Booking.checked_in_at.is_not(None)),
    )
    started, no_shows = db.execute(presence).one()

    ranked = sorted(rooms.values(), key=lambda item: (-item.booked_hours, item.room.building, item.room.code))
    return Occupation(
        weeks=week_list,
        rooms=ranked,
        buildings=all_buildings,
        building=building,
        started=started,
        no_shows=no_shows,
    )



RECENT_COUNT = 8 
SECONDS_PER_DAY = 86400


@dataclass
class RequestStats:
    total: int
    by_status: dict[RequestStatus, int]
    by_type: dict[RequestType, int]
    decided: int 
    average_days: float | None 
    recent: list[AdminRequest]
    late: int
    late_days: int
    late_before: datetime


def request_stats(db: Session, filters: RequestFilters, email: str | None = None) -> RequestStats:
    ids = apply_filters(select(AdminRequest.id), filters)
    if email and email.strip():
        ids = ids.join(User, User.id == AdminRequest.student_id).where(User.email.ilike(f"%{email.strip()}%"))
    chosen = AdminRequest.id.in_(ids.scalar_subquery())

    by_status = {status: 0 for status in RequestStatus}
    grouped = select(AdminRequest.status, func.count()).where(chosen).group_by(AdminRequest.status)
    for status, count in db.execute(grouped):
        by_status[status] = count
    by_type = {request_type: 0 for request_type in RequestType}
    for request_type, count in db.execute(
        select(AdminRequest.request_type, func.count()).where(chosen).group_by(AdminRequest.request_type)
    ):
        by_type[request_type] = count

    delay = func.extract("epoch", AdminRequest.decided_at - AdminRequest.created_at)
    decided, average = db.execute(
        select(func.count(), func.avg(delay)).where(chosen, AdminRequest.decided_at.is_not(None))
    ).one()
    recent = db.scalars(
        select(AdminRequest)
        .where(chosen)
        .options(selectinload(AdminRequest.student))
        .order_by(AdminRequest.created_at.desc(), AdminRequest.id.desc())
        .limit(RECENT_COUNT)
    )
    late_before = late_request_service.late_before(db)
    late = db.scalar(
        select(func.count())
        .select_from(AdminRequest)
        .where(chosen, AdminRequest.status == RequestStatus.EN_ATTENTE, AdminRequest.created_at < late_before)
    )
    return RequestStats(
        total=sum(by_status.values()),
        by_status=by_status,
        by_type=by_type,
        decided=decided,
        average_days=round(float(average) / SECONDS_PER_DAY, 1) if average is not None else None,
        recent=list(recent),
        late=late or 0,
        late_days=late_request_service.alert_days(db),
        late_before=late_before,
    )
