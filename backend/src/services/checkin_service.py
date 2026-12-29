from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from src.config import settings
from src.models.booking import Booking, BookingStatus
from src.models.user import Role, User
from src.services import audit_service, booking_notices, booking_service, campus_clock, setting_service, waitlist_service
from src.services.common import ServiceError
from src.services.setting_service import SettingKey

SYSTEM = "système (CronJob)"
NOT_CONFIRMED = "Seule une réservation confirmée permet de confirmer sa présence."
ALREADY_CHECKED_IN = "Votre présence est déjà confirmée."
TOO_EARLY = "La présence se confirme à partir de {start:%H:%M}, au début de la réservation."
TOO_LATE = "Trop tard : la présence se confirmait jusqu'à {deadline:%H:%M}."


def delay(db: Session) -> timedelta:
    return timedelta(minutes=setting_service.get_int(db, SettingKey.CHECKIN_DELAY_MINUTES))


def deadline(booking: Booking, allowed: timedelta) -> datetime:
    return min(booking.end_at, booking.start_at + allowed)


def refusal(booking: Booking, allowed: timedelta, now: datetime) -> ServiceError | None:
    if booking.status != BookingStatus.CONFIRMEE:
        return ServiceError(409, NOT_CONFIRMED)
    if booking.checked_in_at is not None:
        return ServiceError(409, ALREADY_CHECKED_IN)
    if now < booking.start_at:
        return ServiceError(409, TOO_EARLY.format(start=campus_clock.local(booking.start_at)))
    if now >= deadline(booking, allowed):
        return ServiceError(409, TOO_LATE.format(deadline=campus_clock.local(deadline(booking, allowed))))
    return None


def check_in(db: Session, user: User, booking_id: int, ip: str | None, now: datetime | None = None) -> Booking:
    booking = db.scalar(
        select(Booking).where(Booking.id == booking_id, Booking.holder_id == user.id).with_for_update()
    )
    if booking is None:
        raise ServiceError(404, booking_service.BOOKING_NOT_FOUND)
    now = now or campus_clock.now()
    problem = refusal(booking, delay(db), now)
    if problem is not None:
        raise problem
    booking.checked_in_at = now
    target = f"réservation {booking.id} : {booking_service.describe(booking)}"
    audit_service.record(db, "BOOKING_CHECKED_IN", actor=user, target=target, ip=ip)
    db.commit()
    return booking


def recent_no_shows(db: Session, user: User, now: datetime) -> int:
    since = now - timedelta(days=settings.no_show_window_days)
    return (
        db.scalar(
            select(func.count())
            .select_from(Booking)
            .where(
                Booking.holder_id == user.id,
                Booking.status == BookingStatus.NON_HONOREE,
                Booking.start_at > since,
            )
        )
        or 0
    )


def release_no_shows(db: Session, now: datetime | None = None) -> int:
    now = now or campus_clock.now()
    limit = func.least(Booking.end_at, Booking.start_at + delay(db))
    missed = db.scalars(
        select(Booking)
        .where(Booking.status == BookingStatus.CONFIRMEE, Booking.checked_in_at.is_(None), limit <= now)
        .options(selectinload(Booking.room), selectinload(Booking.holder))
        .order_by(Booking.start_at, Booking.id)
        .with_for_update(skip_locked=True, of=Booking)
    ).all()
    for booking in missed:
        booking.status = BookingStatus.NON_HONOREE
        db.flush()
        holder = booking.holder
        count = recent_no_shows(db, holder, now)
        target = f"réservation {booking.id} : {booking_service.describe(booking)}"
        audit_service.record(db, "BOOKING_NO_SHOW", actor_email=SYSTEM, target=target)
        suspended = holder.role == Role.ETUDIANT and count >= settings.no_show_limit
        if suspended:
            holder.booking_suspended_until = now + timedelta(days=settings.suspension_days)
            until = campus_clock.local(holder.booking_suspended_until)
            audit_service.record(
                db, "BOOKING_RIGHT_SUSPENDED", actor_email=SYSTEM, target=f"{holder.email} jusqu'au {until:%d/%m/%Y %H:%M}"
            )
        booking_notices.no_show(db, booking, count, holder.booking_suspended_until if suspended else None)
        waitlist_service.slot_freed(db, booking.room, booking.start_at, booking.end_at, now)
    db.commit()
    return len(missed)
