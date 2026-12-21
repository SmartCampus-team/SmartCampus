from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from sqlalchemy import func, select, true
from sqlalchemy.orm import Session
from src.models.booking import OCCUPYING_STATUSES, Booking, BookingStatus
from src.models.user import Role, User
from src.services import campus_clock, setting_service
from src.services.common import ServiceError
from src.services.setting_service import SettingKey

TOO_FAR = "Réservation trop lointaine : {who} réserve au plus {days} jours à l'avance, soit jusqu'au {last:%d/%m/%Y}."
UPCOMING_QUOTA = (
    "Quota atteint : un étudiant a au plus {limit} réservations à venir. Annulez-en une pour en créer une autre."
)
WEEKLY_QUOTA = "Quota atteint : un étudiant réserve au plus {limit} h de salle par semaine (du lundi au samedi)."
UPCOMING_REASON = "Hors quota : déjà {count} réservations à venir (au plus {limit})"
WEEKLY_REASON = "Hors quota : plus de {limit} h de salle dans la semaine"

WHO = {Role.ETUDIANT: "un étudiant", Role.ENSEIGNANT: "un enseignant"}
HORIZON_KEYS = {Role.ETUDIANT: SettingKey.HORIZON_DAYS_STUDENT, Role.ENSEIGNANT: SettingKey.HORIZON_DAYS_TEACHER}

WEEKLY_STATUSES = (*OCCUPYING_STATUSES, BookingStatus.TERMINEE)


def check_horizon(db: Session, user: User, start_at: datetime, today: date | None = None) -> None:
    days = setting_service.get_int(db, HORIZON_KEYS[user.role])
    last = (today or campus_clock.today()) + timedelta(days=days)
    if campus_clock.local(start_at).date() > last:
        raise ServiceError(400, TOO_FAR.format(who=WHO[user.role], days=days, last=last))


def week_bounds(day: date) -> tuple[datetime, datetime]:
    monday = day - timedelta(days=day.weekday())
    return campus_clock.at(monday, time(0)), campus_clock.at(monday + timedelta(days=7), time(0))


@dataclass
class QuotaExceeded:
    message: str  
    reason: str


def check_quotas(
    db: Session,
    user: User,
    start_at: datetime,
    end_at: datetime,
    now: datetime | None = None,
    exclude_id: int | None = None,
) -> None:
    exceeded = quota_exceeded(db, user, start_at, end_at, now, exclude_id)
    if exceeded is not None:
        raise ServiceError(400, exceeded.message)


def quota_exceeded(
    db: Session,
    user: User,
    start_at: datetime,
    end_at: datetime,
    now: datetime | None = None,
    exclude_id: int | None = None,
) -> QuotaExceeded | None:
    
    if user.role != Role.ETUDIANT:
        return None
    now = now or campus_clock.now()
    others = Booking.id != exclude_id if exclude_id is not None else true()

    limit = setting_service.get_int(db, SettingKey.MAX_UPCOMING_BOOKINGS_STUDENT)
    upcoming = db.scalar(
        select(func.count())
        .select_from(Booking)
        .where(Booking.holder_id == user.id, Booking.status.in_(OCCUPYING_STATUSES), Booking.start_at > now, others)
    )
    if upcoming >= limit:
        reason = UPCOMING_REASON.format(count=upcoming, limit=limit)
        return QuotaExceeded(message=UPCOMING_QUOTA.format(limit=limit), reason=reason)

    hours = setting_service.get_int(db, SettingKey.MAX_WEEKLY_HOURS_STUDENT)
    week_start, week_end = week_bounds(campus_clock.local(start_at).date())
    booked = db.scalars(
        select(Booking).where(
            Booking.holder_id == user.id,
            Booking.status.in_(WEEKLY_STATUSES),
            Booking.start_at >= week_start,
            Booking.start_at < week_end,
            others,
        )
    )
    total = sum((booking.end_at - booking.start_at for booking in booked), timedelta()) + (end_at - start_at)
    if total > timedelta(hours=hours):
        return QuotaExceeded(message=WEEKLY_QUOTA.format(limit=hours), reason=WEEKLY_REASON.format(limit=hours))
    return None
