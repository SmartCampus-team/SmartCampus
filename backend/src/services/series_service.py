import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session
from src.models.booking import Booking, BookingStatus
from src.models.room import Room
from src.models.user import User
from src.services import (
    audit_service,
    booking_notices,
    booking_service,
    campus_clock,
    priority_service,
    quota_service,
    setting_service,
    waitlist_service,
)
from src.services.common import ServiceError
from src.services.setting_service import SettingKey

BEYOND_SEMESTER = "La série ne peut pas dépasser la fin du semestre, le {end:%d/%m/%Y}."
TOO_SHORT = "Choisissez une date de fin au moins une semaine après la première séance."
CONFLICTS = "{count} séance{plural} en conflit : créez la série sans elles ou choisissez un autre créneau."
ALL_IN_CONFLICT = "Toutes les séances sont en conflit : choisissez un autre créneau ou une autre salle."
SERIES_NOT_FOUND = "Série introuvable."
SERIES_CANCELLED = "Série annulée par son titulaire"


@dataclass
class Occurrence:
    day: date
    start_at: datetime
    end_at: datetime
    problem: str | None  
    priority: bool = False  # séance prise à un étudiant


@dataclass
class SeriesPlan:
    room: Room
    occurrences: list[Occurrence]
    approval_reason: str | None  
    @property
    def conflicts(self) -> list[Occurrence]:
        return [occurrence for occurrence in self.occurrences if occurrence.problem]

    @property
    def free(self) -> list[Occurrence]:
        return [occurrence for occurrence in self.occurrences if not occurrence.problem]


def semester_end(db: Session) -> date:
    return setting_service.get_date(db, SettingKey.SEMESTER_END_DATE)


def plan_series(
    db: Session, user: User, room_id: int, day: date, start: time, end: time, until: date, participants: int
) -> SeriesPlan:
    booking_service.check_slot(user, day, start, end) 
    quota_service.check_horizon(db, user, campus_clock.at(day, start)) 
    last = semester_end(db)
    if until > last:
        raise ServiceError(400, BEYOND_SEMESTER.format(end=last))
    if until < day + timedelta(days=7):
        raise ServiceError(400, TOO_SHORT)
    room = booking_service.lock_room(db, room_id)  
    approval_reason = booking_service.check_room(room, participants, user) 
    occurrences = []
    now = campus_clock.now()
    current = day
    while current <= until:
        start_at, end_at = campus_clock.at(current, start), campus_clock.at(current, end)
        problem = None
        priority = bool(priority_service.displaceable(db, user, room, start_at, end_at, now))
        if not priority:
            try:
                booking_service.check_free(db, room, start_at, end_at)
            except ServiceError as error:
                problem = error.message
        occurrences.append(
            Occurrence(day=current, start_at=start_at, end_at=end_at, problem=problem, priority=priority)
        )
        current += timedelta(days=7)
    return SeriesPlan(room=room, occurrences=occurrences, approval_reason=approval_reason)


def create_series(
    db: Session,
    user: User,
    room_id: int,
    day: date,
    start: time,
    end: time,
    until: date,
    purpose: str,
    participants: int,
    skip_conflicts: bool,
    ip: str | None,
) -> tuple[list[Booking], list[Occurrence]]:
    plan = plan_series(db, user, room_id, day, start, end, until, participants)
    conflicts = plan.conflicts
    if not plan.free:
        raise ServiceError(409, ALL_IN_CONFLICT)
    if conflicts and not skip_conflicts:
        plural = "s" if len(conflicts) > 1 else ""
        raise ServiceError(409, CONFLICTS.format(count=len(conflicts), plural=plural))

    series_id = str(uuid.uuid4())
    status = BookingStatus.EN_ATTENTE if plan.approval_reason else BookingStatus.CONFIRMEE
    now = campus_clock.now()
    created, displaced = [], []
    for occurrence in plan.free:
        if occurrence.priority:
            displaced += priority_service.take(db, user, plan.room, occurrence.start_at, occurrence.end_at, ip, now)
        booking = Booking(
            room=plan.room,
            holder=user,
            start_at=occurrence.start_at,
            end_at=occurrence.end_at,
            purpose=purpose.strip(),
            participants=participants,
            status=status,
            approval_reason=plan.approval_reason,
            series_id=series_id,
        )
        db.add(booking)
        created.append(booking)
    booking_service.save(db)
    first, last = created[0], created[-1]
    skipped = f" ; {len(conflicts)} séance(s) en conflit écartée(s)" if conflicts else ""
    target = (
        f"série {series_id[:8]} : {booking_service.describe(first)} chaque semaine jusqu'au "
        f"{campus_clock.local(last.start_at):%d/%m/%Y}, {len(created)} réservations{skipped}"
    )
    audit_service.record(db, "BOOKING_SERIES_CREATED", actor=user, target=target[:255], ip=ip)
    booking_notices.series_created(db, created, len(conflicts))
    priority_service.announce(db, displaced, now)
    db.commit()
    return created, conflicts


def cancel_series(db: Session, user: User, series_id: str, ip: str | None) -> list[Booking]:
    bookings = list(
        db.scalars(
            select(Booking)
            .where(Booking.series_id == series_id, Booking.holder_id == user.id)
            .order_by(Booking.start_at)
            .with_for_update()
        )
    )
    if not bookings:
        raise ServiceError(404, SERIES_NOT_FOUND)
    rules = booking_service.cancel_rules(db, user)
    cancelled = [booking for booking in bookings if rules.refusal(booking) is None]
    for booking in cancelled:
        booking.status = BookingStatus.ANNULEE
        booking.cancelled_at = rules.now
        booking.cancel_reason = SERIES_CANCELLED
    if cancelled:
        target = f"série {series_id[:8]} : {booking_service.describe(cancelled[0])}… ; {len(cancelled)} annulée(s)"
        audit_service.record(db, "BOOKING_SERIES_CANCELLED", actor=user, target=target[:255], ip=ip)
        booking_notices.series_cancelled(db, cancelled)
        for booking in cancelled:
            waitlist_service.slot_freed(db, booking.room, booking.start_at, booking.end_at, rules.now)
    db.commit()
    return cancelled
