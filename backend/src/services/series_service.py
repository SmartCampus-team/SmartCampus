"""Réservations récurrentes hebdomadaires (SC-52 : EF-BOOK-07, RG-01, RG-04).

Un enseignant réserve la même salle, le même jour de la semaine et aux mêmes heures, chaque semaine
jusqu'à une date de fin qui ne dépasse pas la fin du semestre (paramètre semester_end_date).
La première séance respecte l'horizon de 30 jours ; les suivantes peuvent le dépasser jusqu'à la fin
du semestre (RG-04).

Avant la création, les séances en conflit (réservation ou blocage sur le créneau) sont listées :
l'enseignant crée la série sans elles, ou abandonne. Les séances partagent un identifiant de série :
on annule une séance seule (route habituelle) ou toute la série.
"""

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
    quota_service,
    setting_service,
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
    problem: str | None  # raison du conflit ; None : la séance est libre


@dataclass
class SeriesPlan:
    room: Room
    occurrences: list[Occurrence]
    approval_reason: str | None  # amphithéâtre : chaque séance attend la validation (SC-50)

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
    """Les séances de la série, chacune libre ou en conflit ; 400, 404 ou 409 si la série est impossible."""
    booking_service.check_slot(user, day, start, end)  # grille, jour ouvré, à venir, durée (RG-03)
    quota_service.check_horizon(db, user, campus_clock.at(day, start))  # la première séance (RG-04)
    last = semester_end(db)
    if until > last:
        raise ServiceError(400, BEYOND_SEMESTER.format(end=last))
    if until < day + timedelta(days=7):
        raise ServiceError(400, TOO_SHORT)
    room = booking_service.lock_room(db, room_id)  # 404 si inconnue ou archivée
    approval_reason = booking_service.check_room(room, participants, user)  # hors service, capacité
    occurrences = []
    current = day
    while current <= until:
        start_at, end_at = campus_clock.at(current, start), campus_clock.at(current, end)
        try:
            booking_service.check_free(db, room, start_at, end_at)
            problem = None
        except ServiceError as error:
            problem = error.message
        occurrences.append(Occurrence(day=current, start_at=start_at, end_at=end_at, problem=problem))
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
    """Crée une réservation par séance libre ; renvoie les réservations créées et les séances écartées."""
    plan = plan_series(db, user, room_id, day, start, end, until, participants)
    conflicts = plan.conflicts
    if not plan.free:
        raise ServiceError(409, ALL_IN_CONFLICT)
    if conflicts and not skip_conflicts:
        plural = "s" if len(conflicts) > 1 else ""
        raise ServiceError(409, CONFLICTS.format(count=len(conflicts), plural=plural))

    series_id = str(uuid.uuid4())
    status = BookingStatus.EN_ATTENTE if plan.approval_reason else BookingStatus.CONFIRMEE
    created = []
    for occurrence in plan.free:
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
    db.commit()
    return created, conflicts


def cancel_series(db: Session, user: User, series_id: str, ip: str | None) -> list[Booking]:
    """Annule toutes les séances à venir de la série qui peuvent encore l'être (RG-05) ; 404 si elle n'est pas à lui."""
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
    db.commit()
    return cancelled
