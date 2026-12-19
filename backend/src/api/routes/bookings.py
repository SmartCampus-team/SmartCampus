"""Réservations des salles (SC-25 : EF-BOOK-01), « Mes réservations » (SC-28 : EF-BOOK-03),
annulation (SC-29 : EF-BOOK-04, RG-05), modification (SC-30 : EF-BOOK-05) et validation des
demandes d'amphithéâtre et hors quota par le gestionnaire (SC-50 : EF-BOOK-06, RG-07, RG-09),
réservations récurrentes hebdomadaires des enseignants (SC-52 : EF-BOOK-07, RG-01, RG-04)."""

from datetime import date as Date
from datetime import datetime, time
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.api.routes.rooms import client_ip
from src.database import get_db
from src.models.booking import Booking, BookingStatus
from src.models.room import RoomType
from src.models.user import Role, User
from src.services import approval_service, booking_service, campus_clock, series_service
from src.services.booking_service import BOOKING_ROLES, BookingChanges, CancelRules

router = APIRouter(prefix="/api/bookings", tags=["bookings"])

Booker = Annotated[User, Depends(require_roles(*BOOKING_ROLES))]
# Le titulaire annule sa réservation ; le gestionnaire annule n'importe laquelle (SC-29)
Canceller = Annotated[User, Depends(require_roles(*BOOKING_ROLES, Role.GESTIONNAIRE))]
Manager = Annotated[User, Depends(require_roles(Role.GESTIONNAIRE))]
# Récurrence (SC-52) : réservée à l'enseignant ; un étudiant reçoit 403
Teacher = Annotated[User, Depends(require_roles(Role.ENSEIGNANT))]
Db = Annotated[Session, Depends(get_db)]

Purpose = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


class BookingCreate(BaseModel):
    room_id: int
    date: Date = Field(description="Jour, AAAA-MM-JJ")
    start: time = Field(description="Début, HH:MM")
    end: time = Field(description="Fin, HH:MM")
    purpose: Purpose = Field(examples=["Révision en groupe"])
    participants: int = Field(ge=1, le=1000)


class BookingUpdate(BaseModel):
    """Seuls les champs envoyés changent (SC-30)."""

    room_id: int | None = None
    date: Date | None = None
    start: time | None = None
    end: time | None = None
    purpose: Purpose | None = None
    participants: int | None = Field(default=None, ge=1, le=1000)


class BookingRoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    building: str
    room_type: RoomType
    capacity: int


class BookingOut(BaseModel):
    """Une réservation, avec ses horaires à l'heure du campus."""

    id: int
    room: BookingRoomOut
    date: Date
    start: time
    end: time
    purpose: str
    participants: int
    status: BookingStatus
    created_at: datetime
    # Annulation (SC-29) : bouton actif ou non, et pourquoi ; date et motif une fois annulée
    can_cancel: bool
    cancel_refusal: str | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    # Modification (SC-30) : réservation non commencée, par son titulaire
    can_edit: bool
    # Validation (SC-50) : pourquoi la demande attend, puis le motif d'un refus et la date de décision
    approval_reason: str | None
    decision_reason: str | None
    decided_at: datetime | None
    # Série hebdomadaire (SC-52) : identifiant partagé par ses séances
    series_id: str | None


class BookingCancel(BaseModel):
    reason: str | None = Field(default=None, max_length=200, description="Motif, facultatif")


def booking_out(booking: Booking, rules: CancelRules) -> BookingOut:
    start, end = campus_clock.local(booking.start_at), campus_clock.local(booking.end_at)
    refusal = rules.refusal(booking)
    return BookingOut(
        id=booking.id,
        room=BookingRoomOut.model_validate(booking.room),
        date=start.date(),
        start=start.time(),
        end=end.time(),
        purpose=booking.purpose,
        participants=booking.participants,
        status=booking.status,
        created_at=booking.created_at,
        can_cancel=refusal is None,
        cancel_refusal=refusal.message if refusal else None,
        cancelled_at=booking.cancelled_at,
        cancel_reason=booking.cancel_reason,
        can_edit=booking_service.can_edit(booking, rules.user, rules.now),
        approval_reason=booking.approval_reason,
        decision_reason=booking.decision_reason,
        decided_at=booking.decided_at,
        series_id=booking.series_id,
    )


class MyBookingsOut(BaseModel):
    """Les trois onglets de « Mes réservations »."""

    upcoming: list[BookingOut]
    past: list[BookingOut]
    cancelled: list[BookingOut]


@router.get("/me", response_model=MyBookingsOut)
def my_bookings(user: Booker, db: Db) -> MyBookingsOut:
    """Mes réservations à venir (la plus proche d'abord), passées et annulées (les plus récentes d'abord).

    Seules les réservations de l'utilisateur connecté sont renvoyées (RG-12).
    """
    rules = booking_service.cancel_rules(db, user)
    mine = booking_service.list_mine(db, user, rules.now)
    return MyBookingsOut(
        upcoming=[booking_out(booking, rules) for booking in mine.upcoming],
        past=[booking_out(booking, rules) for booking in mine.past],
        cancelled=[booking_out(booking, rules) for booking in mine.cancelled],
    )


@router.post("", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(body: BookingCreate, request: Request, user: Booker, db: Db) -> BookingOut:
    """Réserve une salle sur un créneau : la réservation est créée « Confirmée ».

    Elle est créée « En attente » de validation (SC-50) pour un amphithéâtre demandé par un enseignant
    ou pour un étudiant qui dépasse un quota ; approval_reason dit pourquoi.
    400 : créneau hors grille ou déjà commencé, trop long pour le rôle (2 h étudiant, 4 h enseignant),
    trop de participants pour la salle, amphithéâtre demandé par un étudiant ; 404 : salle inconnue ou
    archivée ; 409 : salle hors service ou créneau pris ; 403 : rôle qui ne réserve pas.
    """
    booking = booking_service.create_booking(
        db, user, body.room_id, body.date, body.start, body.end, body.purpose, body.participants, client_ip(request)
    )
    return booking_out(booking, booking_service.cancel_rules(db, user))


@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(
    booking_id: int, request: Request, user: Canceller, db: Db, body: BookingCancel | None = None
) -> BookingOut:
    """Annule une réservation : elle passe « Annulée » et le créneau redevient libre ; jamais supprimée.

    Le titulaire annule jusqu'à 2 h avant le début (RG-05) ; le gestionnaire à tout moment.
    404 : réservation inconnue ou d'un autre utilisateur ; 409 : déjà annulée, terminée ou trop tard.
    """
    reason = body.reason if body else None
    booking = booking_service.cancel_booking(db, user, booking_id, reason, client_ip(request))
    return booking_out(booking, booking_service.cancel_rules(db, user))


@router.patch("/{booking_id}", response_model=BookingOut)
def update_booking(booking_id: int, body: BookingUpdate, request: Request, user: Booker, db: Db) -> BookingOut:
    """Modifie une réservation non commencée : autre créneau, autre salle, motif ou participants.

    Mêmes contrôles qu'à la création (grille, durée, horizon, quotas, capacité, chevauchements) ;
    si l'un refuse, la réservation d'origine reste intacte. L'ancien et le nouveau créneau sont journalisés.
    409 : réservation commencée, annulée ou créneau pris ; 404 : réservation d'un autre utilisateur.
    """
    changes = BookingChanges(
        room_id=body.room_id,
        day=body.date,
        start=body.start,
        end=body.end,
        purpose=body.purpose,
        participants=body.participants,
    )
    booking = booking_service.update_booking(db, user, booking_id, changes, client_ip(request))
    return booking_out(booking, booking_service.cancel_rules(db, user))


class HolderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_name: str
    email: str
    role: Role


class PendingBookingOut(BookingOut):
    holder: HolderOut


class RejectIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]


def pending_out(booking: Booking, rules: CancelRules) -> PendingBookingOut:
    return PendingBookingOut(**booking_out(booking, rules).model_dump(), holder=HolderOut.model_validate(booking.holder))


@router.get("/pending", response_model=list[PendingBookingOut])
def pending_bookings(manager: Manager, db: Db) -> list[PendingBookingOut]:
    """Demandes à valider (SC-50) : amphithéâtres et hors quota, la plus proche d'abord."""
    rules = booking_service.cancel_rules(db, manager)
    return [pending_out(booking, rules) for booking in approval_service.list_pending(db)]


@router.post("/{booking_id}/approve", response_model=PendingBookingOut)
def approve_booking(booking_id: int, request: Request, manager: Manager, db: Db) -> PendingBookingOut:
    """Valide la demande : « Confirmée ». 409 si elle n'attend plus de décision ou a commencé."""
    booking = approval_service.approve(db, manager, booking_id, client_ip(request))
    return pending_out(booking, booking_service.cancel_rules(db, manager))


@router.post("/{booking_id}/reject", response_model=PendingBookingOut)
def reject_booking(booking_id: int, body: RejectIn, request: Request, manager: Manager, db: Db) -> PendingBookingOut:
    """Refuse la demande avec un motif obligatoire : « Refusée », le créneau redevient libre."""
    booking = approval_service.reject(db, manager, booking_id, body.reason, client_ip(request))
    return pending_out(booking, booking_service.cancel_rules(db, manager))


# Réservations récurrentes hebdomadaires (SC-52)


class SeriesIn(BookingCreate):
    until: Date = Field(description="Dernière date possible d'une séance, au plus la fin du semestre")


class SeriesCreate(SeriesIn):
    skip_conflicts: bool = Field(default=False, description="Créer la série sans les séances en conflit")


class OccurrenceOut(BaseModel):
    date: Date
    start: time
    end: time
    available: bool
    problem: str | None  # raison du conflit


class SeriesPreviewOut(BaseModel):
    occurrences: list[OccurrenceOut]
    free: int
    conflicts: int
    approval_reason: str | None  # amphithéâtre : chaque séance attend la validation (SC-50)


class SeriesCreatedOut(BaseModel):
    series_id: str
    created: list[BookingOut]
    skipped: list[OccurrenceOut]


class SemesterOut(BaseModel):
    semester_end: Date


class SeriesCancelledOut(BaseModel):
    cancelled: int


def occurrence_out(occurrence: series_service.Occurrence) -> OccurrenceOut:
    start, end = campus_clock.local(occurrence.start_at), campus_clock.local(occurrence.end_at)
    return OccurrenceOut(
        date=occurrence.day,
        start=start.time(),
        end=end.time(),
        available=occurrence.problem is None,
        problem=occurrence.problem,
    )


@router.get("/series/semester", response_model=SemesterOut)
def semester(teacher: Teacher, db: Db) -> SemesterOut:
    """Fin du semestre : la dernière date possible d'une série (paramètre de SC-59)."""
    return SemesterOut(semester_end=series_service.semester_end(db))


@router.post("/series/preview", response_model=SeriesPreviewOut)
def preview_series(body: SeriesIn, teacher: Teacher, db: Db) -> SeriesPreviewOut:
    """Les séances de la série, chaque semaine jusqu'à la date de fin, avec celles en conflit ; rien n'est créé."""
    plan = series_service.plan_series(
        db, teacher, body.room_id, body.date, body.start, body.end, body.until, body.participants
    )
    db.rollback()  # libère le verrou de la salle : l'aperçu n'enregistre rien
    return SeriesPreviewOut(
        occurrences=[occurrence_out(occurrence) for occurrence in plan.occurrences],
        free=len(plan.free),
        conflicts=len(plan.conflicts),
        approval_reason=plan.approval_reason,
    )


@router.post("/series", response_model=SeriesCreatedOut, status_code=status.HTTP_201_CREATED)
def create_series(body: SeriesCreate, request: Request, teacher: Teacher, db: Db) -> SeriesCreatedOut:
    """Crée une réservation par séance libre, toutes avec le même identifiant de série.

    409 si des séances sont en conflit et que skip_conflicts est faux, ou si toutes le sont ;
    400 si la date de fin dépasse la fin du semestre ou si la première séance dépasse l'horizon.
    """
    created, skipped = series_service.create_series(
        db,
        teacher,
        body.room_id,
        body.date,
        body.start,
        body.end,
        body.until,
        body.purpose,
        body.participants,
        body.skip_conflicts,
        client_ip(request),
    )
    rules = booking_service.cancel_rules(db, teacher)
    return SeriesCreatedOut(
        series_id=created[0].series_id or "",
        created=[booking_out(booking, rules) for booking in created],
        skipped=[occurrence_out(occurrence) for occurrence in skipped],
    )


@router.post("/series/{series_id}/cancel", response_model=SeriesCancelledOut)
def cancel_series(series_id: str, request: Request, user: Booker, db: Db) -> SeriesCancelledOut:
    """Annule toutes les séances à venir de ma série (celles encore annulables, RG-05) ; 404 si elle n'est pas à moi."""
    cancelled = series_service.cancel_series(db, user, series_id, client_ip(request))
    return SeriesCancelledOut(cancelled=len(cancelled))
