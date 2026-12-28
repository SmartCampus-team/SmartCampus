from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.booking import OCCUPYING_STATUSES, Booking, BookingStatus
from src.models.room import Room
from src.models.user import Role, User
from src.services import audit_service, booking_notices, booking_service, campus_clock, conflict_service, waitlist_service

DISPLACED = "Salle attribuée à un enseignant (priorité enseignant)"


def can_take(user: User, booking: Booking, now: datetime) -> bool:
    """Un enseignant passe avant un étudiant, tant que la réservation de l'étudiant n'a pas commencé."""
    return (
        user.role == Role.ENSEIGNANT
        and booking.holder.role == Role.ETUDIANT
        and booking.status in OCCUPYING_STATUSES
        and booking.start_at > now
    )


def displaceable(
    db: Session,
    user: User,
    room: Room,
    start_at: datetime,
    end_at: datetime,
    now: datetime,
    exclude_id: int | None = None,
) -> list[Booking]:
    """Réservations d'étudiants à déplacer ; liste vide si un seul obstacle (enseignant, blocage…) demeure."""
    bookings, blockings = conflict_service.occupations(db, room, start_at, end_at, user, exclude_id)
    if blockings or not all(can_take(user, booking, now) for booking in bookings):
        return []
    return bookings


def take(
    db: Session,
    user: User,
    room: Room,
    start_at: datetime,
    end_at: datetime,
    ip: str | None,
    now: datetime,
    exclude_id: int | None = None,
) -> list[Booking]:
    """Annule les réservations d'étudiants qui gênent. À appeler sous le verrou de la salle, avant check_free."""
    ids = [booking.id for booking in displaceable(db, user, room, start_at, end_at, now, exclude_id)]
    if not ids:
        return []
    displaced = list(
        db.scalars(
            select(Booking)
            .where(Booking.id.in_(ids), Booking.status.in_(OCCUPYING_STATUSES))
            .order_by(Booking.start_at)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    for booking in displaced:
        booking.status = BookingStatus.ANNULEE
        booking.cancelled_at = now
        booking.cancel_reason = DISPLACED
        target = f"réservation {booking.id} : {booking_service.describe(booking)} (priorité enseignant)"
        audit_service.record(db, "BOOKING_CANCELLED", actor=user, target=target[:255], ip=ip)
    db.flush()  # libère la contrainte ex_bookings_no_overlap avant l'ajout de la nouvelle réservation
    return displaced


def announce(db: Session, displaced: list[Booking], now: datetime) -> None:
    """Prévient chaque étudiant, avec les salles libres sur son créneau. À appeler après save."""
    for booking in displaced:
        start, end = campus_clock.local(booking.start_at), campus_clock.local(booking.end_at)
        rooms = conflict_service.other_rooms(
            db, booking.holder, booking.room, start.date(), start.time(), end.time(), booking.participants
        )
        booking_notices.displaced_by_teacher(db, booking, rooms)
        waitlist_service.slot_freed(db, booking.room, booking.start_at, booking.end_at, now)
