from dataclasses import dataclass, field
from datetime import date, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from src.config import settings
from src.models.admin_request import AdminRequest, RequestStatus, RequestType
from src.models.booking import Booking, BookingStatus
from src.models.room import Room, RoomStatus
from src.models.user import User
from src.services import campus_clock
from src.services.request_service import RequestFilters, apply_filters
from src.services.common import ServiceError

OCCUPIED = (BookingStatus.CONFIRMEE, BookingStatus.TERMINEE)
OPEN_DAYS_PER_WEEK = 6
MAX_WEEKS = 26
NO_SHOW_UNAVAILABLE = "Le check-in (SC-10) n'est pas encore livré : l'indicateur s'affichera ensuite."
UNKNOWN_BUILDING = "Bâtiment inconnu : « {building} »."


def hours_per_room_week() -> int:
    """72 h : 12 h ouvrables par jour × 6 jours."""
    return (settings.closing_hour - settings.opening_hour) * OPEN_DAYS_PER_WEEK


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def rate(booked: float, available: float) -> float:
    return round(booked / available, 4) if available else 0.0


@dataclass
class RoomOccupation:
    room: Room
    weeks: list[float] = field(default_factory=list)  # heures réservées, semaine par semaine
    bookings: int = 0

    @property
    def booked_hours(self) -> float:
        return round(sum(self.weeks), 2)


@dataclass
class Occupation:
    weeks: list[date]  # lundis
    rooms: list[RoomOccupation]  # la plus demandée d'abord
    buildings: list[str]  # pour le filtre, tous bâtiments confondus
    building: str | None


def occupation(db: Session, start: date | None = None, weeks: int = 4, building: str | None = None) -> Occupation:
    """Heures réservées par salle et par semaine, sur `weeks` semaines à partir de la semaine de `start`
    (par défaut : la semaine en cours et les précédentes).
    """
    all_buildings = sorted(set(db.scalars(select(Room.building).where(Room.status != RoomStatus.ARCHIVEE))))
    if building and building not in all_buildings:
        raise ServiceError(422, UNKNOWN_BUILDING.format(building=building))
    first = monday(start) if start else monday(campus_clock.today()) - timedelta(weeks=weeks - 1)
    week_list = [first + timedelta(weeks=index) for index in range(weeks)]

    rooms_query = select(Room).where(Room.status != RoomStatus.ARCHIVEE)
    if building:
        rooms_query = rooms_query.where(Room.building == building)
    rooms = {room.id: RoomOccupation(room, [0.0] * weeks) for room in db.scalars(rooms_query)}

    local_start = func.timezone(settings.campus_timezone, Booking.start_at)  # heure du campus, sans fuseau
    week = func.date(func.date_trunc("week", local_start))  # lundi de la semaine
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

    ranked = sorted(rooms.values(), key=lambda item: (-item.booked_hours, item.room.building, item.room.code))
    return Occupation(weeks=week_list, rooms=ranked, buildings=all_buildings, building=building)



RECENT_COUNT = 8  # demandes récentes du tableau de bord de la scolarité
SECONDS_PER_DAY = 86400


@dataclass
class RequestStats:
    total: int
    by_status: dict[RequestStatus, int]
    by_type: dict[RequestType, int]
    decided: int  # demandes décidées (acceptées ou refusées, terminées comprises)
    average_days: float | None  # du dépôt à la décision ; None sans décision
    recent: list[AdminRequest]


def request_stats(db: Session, filters: RequestFilters, email: str | None = None) -> RequestStats:
    """Indicateurs de la scolarité, calculés par PostgreSQL sur les demandes qui passent les filtres."""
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
    return RequestStats(
        total=sum(by_status.values()),
        by_status=by_status,
        by_type=by_type,
        decided=decided,
        average_days=round(float(average) / SECONDS_PER_DAY, 1) if average is not None else None,
        recent=list(recent),
    )
