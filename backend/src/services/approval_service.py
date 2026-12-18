"""Validation des demandes d'amphithéâtre et hors quota par le gestionnaire (SC-50 : EF-BOOK-06, RG-07, RG-09).

Une demande « En attente » occupe déjà le créneau. Le gestionnaire la valide (« Confirmée ») ou la
refuse avec un motif (« Refusée » : le créneau redevient libre). Sans décision 24 h avant son début,
elle est refusée automatiquement par le CronJob (src/jobs.py). Chaque décision écrit dans AuditLog.

SC-51 (EF-NOTIF-03) : le demandeur reçoit chaque décision et son motif, par e-mail et dans l'application.
"""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from src.config import settings
from src.models.booking import Booking, BookingStatus
from src.models.user import User
from src.services import audit_service, booking_notices, booking_service, campus_clock
from src.services.common import ServiceError

NOT_PENDING = "Cette demande n'attend plus de décision : elle est « {status} »."
STARTED = "Cette demande a déjà commencé : elle ne peut plus être validée."
AUTO_REFUSAL = "Refus automatique : aucune décision {hours} h avant le début."
SYSTEM = "système (CronJob)"


def list_pending(db: Session) -> list[Booking]:
    """Demandes en attente de décision, la plus proche d'abord."""
    query = (
        select(Booking)
        .where(Booking.status == BookingStatus.EN_ATTENTE)
        .options(selectinload(Booking.room), selectinload(Booking.holder))
        .order_by(Booking.start_at, Booking.id)
    )
    return list(db.scalars(query))


def pending_booking(db: Session, booking_id: int) -> Booking:
    """La demande, verrouillée le temps de la décision ; 404 si inconnue, 409 si déjà décidée."""
    booking = db.scalar(select(Booking).where(Booking.id == booking_id).with_for_update())
    if booking is None:
        raise ServiceError(404, booking_service.BOOKING_NOT_FOUND)
    if booking.status != BookingStatus.EN_ATTENTE:
        label = booking_notices.STATUS_LABELS[booking.status]
        raise ServiceError(409, NOT_PENDING.format(status=label))
    return booking


def decide(booking: Booking, status: BookingStatus, manager: User | None, reason: str | None, now: datetime) -> None:
    booking.status = status
    booking.decided_at = now
    booking.decided_by = manager
    booking.decision_reason = reason


def approve(db: Session, manager: User, booking_id: int, ip: str | None, now: datetime | None = None) -> Booking:
    """Valide la demande : elle passe « Confirmée »."""
    now = now or campus_clock.now()
    booking = pending_booking(db, booking_id)
    if booking.start_at <= now:
        raise ServiceError(409, STARTED)
    decide(booking, BookingStatus.CONFIRMEE, manager, None, now)
    target = f"réservation {booking.id} : {booking_service.describe(booking)}"
    audit_service.record(db, "BOOKING_APPROVED", actor=manager, target=target, ip=ip)
    booking_notices.decided(db, booking)
    db.commit()
    return booking


def reject(db: Session, manager: User, booking_id: int, reason: str, ip: str | None) -> Booking:
    """Refuse la demande avec un motif : elle passe « Refusée » et libère le créneau."""
    booking = pending_booking(db, booking_id)
    decide(booking, BookingStatus.REFUSEE, manager, reason.strip(), campus_clock.now())
    target = f"réservation {booking.id} : {booking_service.describe(booking)} ; motif : {booking.decision_reason}"
    audit_service.record(db, "BOOKING_REJECTED", actor=manager, target=target[:255], ip=ip)
    booking_notices.decided(db, booking)
    db.commit()
    return booking


def refuse_undecided(db: Session, now: datetime | None = None) -> int:
    """Refuse les demandes sans décision 24 h avant leur début (lancé par le CronJob) ; renvoie leur nombre."""
    now = now or campus_clock.now()
    hours = settings.approval_deadline_hours
    late = db.scalars(
        select(Booking)
        .where(Booking.status == BookingStatus.EN_ATTENTE, Booking.start_at <= now + timedelta(hours=hours))
        .options(selectinload(Booking.room), selectinload(Booking.holder))
        .order_by(Booking.start_at)
        .with_for_update(skip_locked=True, of=Booking)
    ).all()
    for booking in late:
        decide(booking, BookingStatus.REFUSEE, None, AUTO_REFUSAL.format(hours=hours), now)
        target = f"réservation {booking.id} : {booking_service.describe(booking)}"
        audit_service.record(db, "BOOKING_AUTO_REJECTED", actor_email=SYSTEM, target=target)
        booking_notices.decided(db, booking)
    db.commit()
    return len(late)
