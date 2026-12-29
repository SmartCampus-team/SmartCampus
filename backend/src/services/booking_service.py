from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from src.config import settings
from src.models.blocking import Blocking
from src.models.booking import OCCUPYING_STATUSES, Booking, BookingStatus
from src.models.room import Room, RoomStatus, RoomType
from src.models.user import Role, User
from src.services import (
    audit_service,
    booking_notices,
    campus_clock,
    priority_service,
    quota_service,
    room_service,
    setting_service,
    waitlist_service,
)
from src.services.common import ServiceError
from src.services.setting_service import SettingKey

BOOKING_ROLES = (Role.ETUDIANT, Role.ENSEIGNANT)

SLOT_STARTED = "Ce créneau a déjà commencé : choisissez un créneau à venir."
TOO_LONG = "Une réservation dure au plus {duration} pour {who}."
ROOM_OUT_OF_SERVICE = "La salle {code} est hors service : elle ne peut pas être réservée."
AMPHITHEATRE = "Un étudiant ne peut pas demander un amphithéâtre : seuls les enseignants le peuvent."
AMPHITHEATRE_REASON = "Amphithéâtre"  
TOO_MANY_PARTICIPANTS = (
    "La salle {code} compte {capacity} places pour {participants} participants : choisissez une salle plus grande."
)
SLOT_TAKEN = "Créneau déjà réservé : choisissez un autre créneau ou une autre salle."
ROOM_BLOCKED = "Salle bloquée sur ce créneau : {reason}."

BOOKING_NOT_FOUND = "Réservation introuvable."
ALREADY_CANCELLED = "Cette réservation est déjà annulée."
NOT_CANCELLABLE = "Cette réservation ne peut plus être annulée."
FINISHED = "Cette réservation est terminée : elle ne peut plus être annulée."
STARTED = "Cette réservation a déjà commencé : contactez le gestionnaire des salles pour l'annuler."
TOO_LATE = "Annulation impossible moins de {hours} h avant le début : contactez le gestionnaire des salles."
NOT_EDITABLE = "Seule une réservation en attente ou confirmée peut être modifiée."
EDIT_STARTED = "Cette réservation a déjà commencé : elle ne peut plus être modifiée."

SUSPENDED = "Droit de réserver suspendu jusqu'au {until:%d/%m/%Y à %H:%M} : trop de réservations non honorées."

EXCLUSION_VIOLATION = "23P01"

WHO = {Role.ETUDIANT: "un étudiant", Role.ENSEIGNANT: "un enseignant"}


def format_duration(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    if hours == 0:
        return f"{rest} min"
    return f"{hours} h {rest:02d}" if rest else f"{hours} h"


def max_minutes(role: Role) -> int:
    if role == Role.ENSEIGNANT:
        return settings.max_booking_minutes_teacher
    return settings.max_booking_minutes_student


def describe(booking: Booking) -> str:
    start, end = campus_clock.local(booking.start_at), campus_clock.local(booking.end_at)
    return f"{booking.room.code} {start:%d/%m/%Y %H:%M}–{end:%H:%M}"


def check_not_suspended(user: User, now: datetime | None = None) -> None:
    until = user.booking_suspended_until
    if until is not None and until > (now or campus_clock.now()):
        raise ServiceError(403, SUSPENDED.format(until=campus_clock.local(until)))


def check_slot(user: User, day: date, start: time, end: time, now: datetime | None = None) -> tuple[datetime, datetime]:
    now = now or campus_clock.now()
    start_at, end_at = room_service.check_slot(day, start, end, now)
    if start_at <= now:
        raise ServiceError(400, SLOT_STARTED)
    limit = max_minutes(user.role)
    if end_at - start_at > timedelta(minutes=limit):
        raise ServiceError(400, TOO_LONG.format(duration=format_duration(limit), who=WHO[user.role]))
    return start_at, end_at


def check_room(room: Room, participants: int, user: User) -> str | None:
    if room.status != RoomStatus.ACTIVE:
        raise ServiceError(409, ROOM_OUT_OF_SERVICE.format(code=room.code))
    if room.room_type == RoomType.AMPHITHEATRE and user.role != Role.ENSEIGNANT:
        raise ServiceError(400, AMPHITHEATRE)
    if participants > room.capacity:
        raise ServiceError(
            400, TOO_MANY_PARTICIPANTS.format(code=room.code, capacity=room.capacity, participants=participants)
        )
    return AMPHITHEATRE_REASON if room.room_type == RoomType.AMPHITHEATRE else None


@dataclass
class MyBookings:
    upcoming: list[Booking]  
    past: list[Booking]  
    cancelled: list[Booking]


CANCELLED_STATUSES = (BookingStatus.ANNULEE, BookingStatus.REFUSEE)


def list_mine(db: Session, user: User, now: datetime | None = None) -> MyBookings:
    now = now or campus_clock.now()
    bookings = db.scalars(
        select(Booking)
        .where(Booking.holder_id == user.id)
        .options(selectinload(Booking.room))
        .order_by(Booking.start_at)
    ).all()
    mine = MyBookings(upcoming=[], past=[], cancelled=[])
    for booking in bookings:
        if booking.status in CANCELLED_STATUSES:
            mine.cancelled.append(booking)
        elif booking.end_at > now and booking.status in OCCUPYING_STATUSES:
            mine.upcoming.append(booking)
        else:
            mine.past.append(booking)
    mine.past.reverse()
    mine.cancelled.reverse()
    return mine


def lock_room(db: Session, room_id: int) -> Room:

    db.execute(select(Room.id).where(Room.id == room_id).with_for_update())
    return room_service.get_room(db, room_id)


def check_free(db: Session, room: Room, start_at: datetime, end_at: datetime, exclude_id: int | None = None) -> None:

    blocking = db.scalar(
        select(Blocking)
        .where(Blocking.room_id == room.id, Blocking.start_at < end_at, Blocking.end_at > start_at)
        .order_by(Blocking.start_at)
        .limit(1)
    )
    if blocking is not None:
        raise ServiceError(409, ROOM_BLOCKED.format(reason=blocking.reason))

    overlapping = select(Booking.id).where(
        Booking.room_id == room.id,
        Booking.status.in_(OCCUPYING_STATUSES),
        Booking.start_at < end_at,
        Booking.end_at > start_at,
    )
    if exclude_id is not None:
        overlapping = overlapping.where(Booking.id != exclude_id)
    if db.scalar(overlapping.limit(1)) is not None:
        raise ServiceError(409, SLOT_TAKEN)


def save(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) != EXCLUSION_VIOLATION:
            raise
        db.rollback()
        raise ServiceError(409, SLOT_TAKEN) from None


def create_booking(
    db: Session,
    user: User,
    room_id: int,
    day: date,
    start: time,
    end: time,
    purpose: str,
    participants: int,
    ip: str | None,
    priority: bool = False,
) -> Booking:
    check_not_suspended(user)
    now = campus_clock.now()
    start_at, end_at = check_slot(user, day, start, end, now)
    quota_service.check_horizon(db, user, start_at)
    exceeded = quota_service.quota_exceeded(db, user, start_at, end_at)
    room = lock_room(db, room_id)  
    amphitheatre = check_room(room, participants, user)
    displaced = priority_service.take(db, user, room, start_at, end_at, ip, now) if priority else []
    check_free(db, room, start_at, end_at)
    reasons = [reason for reason in (amphitheatre, exceeded.reason if exceeded else None) if reason]

    booking = Booking(
        room=room,
        holder=user,
        start_at=start_at,
        end_at=end_at,
        purpose=purpose.strip(),
        participants=participants,
        status=BookingStatus.EN_ATTENTE if reasons else BookingStatus.CONFIRMEE,
        approval_reason=" ; ".join(reasons) or None,
    )
    db.add(booking)
    save(db) 
    pending = " (en attente de validation)" if reasons else ""
    target = f"réservation {booking.id} : {describe(booking)}{pending}"
    audit_service.record(db, "BOOKING_CREATED", actor=user, target=target, ip=ip)
    waitlist_service.forget(db, user, room, start_at, end_at)
    booking_notices.created(db, booking)
    priority_service.announce(db, displaced, now)
    db.commit()
    return booking


@dataclass
class CancelRules:

    user: User
    notice: timedelta
    checkin_delay: timedelta
    now: datetime

    def refusal(self, booking: Booking) -> ServiceError | None:
        if booking.status == BookingStatus.ANNULEE:
            return ServiceError(409, ALREADY_CANCELLED)
        if booking.status not in OCCUPYING_STATUSES:
            return ServiceError(409, NOT_CANCELLABLE)
        if booking.end_at <= self.now:
            return ServiceError(409, FINISHED)
        if self.user.role == Role.GESTIONNAIRE:
            return None  
        if booking.start_at <= self.now:
            return ServiceError(409, STARTED)
        if booking.start_at - self.now < self.notice:
            return ServiceError(409, TOO_LATE.format(hours=int(self.notice.total_seconds() // 3600)))
        return None


def cancel_rules(db: Session, user: User, now: datetime | None = None) -> CancelRules:
    hours = setting_service.get_int(db, SettingKey.CANCELLATION_NOTICE_HOURS)
    minutes = setting_service.get_int(db, SettingKey.CHECKIN_DELAY_MINUTES)
    return CancelRules(
        user=user,
        notice=timedelta(hours=hours),
        checkin_delay=timedelta(minutes=minutes),
        now=now or campus_clock.now(),
    )


def get_booking(db: Session, user: User, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None or (booking.holder_id != user.id and user.role != Role.GESTIONNAIRE):
        raise ServiceError(404, BOOKING_NOT_FOUND)
    return booking


def cancel_booking(db: Session, user: User, booking_id: int, reason: str | None, ip: str | None) -> Booking:
    booking = get_booking(db, user, booking_id)
    rules = cancel_rules(db, user)
    refusal = rules.refusal(booking)
    if refusal is not None:
        raise refusal

    booking.status = BookingStatus.ANNULEE
    booking.cancelled_at = rules.now
    booking.cancel_reason = (reason or "").strip() or None
    by_manager = " (par le gestionnaire)" if booking.holder_id != user.id else ""
    target = f"réservation {booking.id} : {describe(booking)}{by_manager}"
    audit_service.record(db, "BOOKING_CANCELLED", actor=user, target=target[:255], ip=ip)
    booking_notices.cancelled(db, booking, by_manager=booking.holder_id != user.id)
    waitlist_service.slot_freed(db, booking.room, booking.start_at, booking.end_at, rules.now)
    db.commit()
    return booking


@dataclass
class BookingChanges:

    room_id: int | None = None
    day: date | None = None
    start: time | None = None
    end: time | None = None
    purpose: str | None = None
    participants: int | None = None


def can_edit(booking: Booking, user: User, now: datetime) -> bool:
    return booking.holder_id == user.id and booking.status in OCCUPYING_STATUSES and booking.start_at > now


def update_booking(
    db: Session, user: User, booking_id: int, changes: BookingChanges, ip: str | None, priority: bool = False
) -> Booking:
    booking = get_booking(db, user, booking_id)
    if booking.holder_id != user.id:
        raise ServiceError(404, BOOKING_NOT_FOUND)
    if booking.status not in OCCUPYING_STATUSES:
        raise ServiceError(409, NOT_EDITABLE)
    now = campus_clock.now()
    if booking.start_at <= now:
        raise ServiceError(409, EDIT_STARTED)

    start, end = campus_clock.local(booking.start_at), campus_clock.local(booking.end_at)
    day = changes.day or start.date()
    start_at, end_at = check_slot(user, day, changes.start or start.time(), changes.end or end.time(), now)
    participants = changes.participants or booking.participants
    quota_service.check_horizon(db, user, start_at)
    quota_service.check_quotas(db, user, start_at, end_at, now, exclude_id=booking.id)
    room = lock_room(db, changes.room_id or booking.room_id)
    amphitheatre = check_room(room, participants, user)
    displaced = priority_service.take(db, user, room, start_at, end_at, ip, now, booking.id) if priority else []
    check_free(db, room, start_at, end_at, exclude_id=booking.id)
    if amphitheatre:  
        booking.status, booking.approval_reason = BookingStatus.EN_ATTENTE, amphitheatre
    elif booking.approval_reason == AMPHITHEATRE_REASON: 
        booking.status, booking.approval_reason = BookingStatus.CONFIRMEE, None

    before = describe(booking)
    freed = booking.room, booking.start_at, booking.end_at
    booking.room = room
    booking.start_at, booking.end_at = start_at, end_at
    booking.participants = participants
    if changes.purpose is not None:
        booking.purpose = changes.purpose.strip()
    save(db)
    target = f"réservation {booking.id} : {before} → {describe(booking)}"
    audit_service.record(db, "BOOKING_UPDATED", actor=user, target=target, ip=ip)
    booking_notices.updated(db, booking, before)
    priority_service.announce(db, displaced, now)
    waitlist_service.forget(db, user, room, start_at, end_at)
    waitlist_service.slot_freed(db, *freed, now)
    db.commit()
    return booking
