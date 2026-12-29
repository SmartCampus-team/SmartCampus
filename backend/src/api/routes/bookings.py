from datetime import date as Date
from datetime import datetime, time
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session
from src.api.deps import require_roles
from src.api.routes.rooms import client_ip
from src.database import get_db
from src.models.booking import Booking, BookingStatus
from src.models.room import RoomType
from src.models.user import Role, User
from src.services import (
    approval_service,
    booking_list_service,
    booking_service,
    campus_clock,
    checkin_service,
    conflict_service,
    priority_service,
    series_service,
)
from src.services.booking_list_service import BookingFilters
from src.services.booking_service import BOOKING_ROLES, BookingChanges, CancelRules

router = APIRouter(prefix="/api/bookings", tags=["bookings"])

Booker = Annotated[User, Depends(require_roles(*BOOKING_ROLES))]
Canceller = Annotated[User, Depends(require_roles(*BOOKING_ROLES, Role.GESTIONNAIRE))]
Manager = Annotated[User, Depends(require_roles(Role.GESTIONNAIRE))]
Teacher = Annotated[User, Depends(require_roles(Role.ENSEIGNANT))]
Db = Annotated[Session, Depends(get_db)]

Purpose = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]

class BookingIn(BaseModel):
    room_id: int
    date: Date = Field(description="Jour, AAAA-MM-JJ")
    start: time = Field(description="Début, HH:MM")
    end: time = Field(description="Fin, HH:MM")
    purpose: Purpose = Field(examples=["Révision en groupe"])
    participants: int = Field(ge=1, le=1000)

PRIORITY = Field(default=False, description="Enseignant : prendre la salle réservée par un étudiant")

class BookingCreate(BookingIn):
    priority: bool = PRIORITY

class BookingUpdate(BaseModel):
    room_id: int | None = None
    date: Date | None = None
    start: time | None = None
    end: time | None = None
    purpose: Purpose | None = None
    participants: int | None = Field(default=None, ge=1, le=1000)
    priority: bool = PRIORITY

class BookingRoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    building: str
    room_type: RoomType
    capacity: int

class BookingOut(BaseModel):
    id: int
    room: BookingRoomOut
    date: Date
    start: time
    end: time
    purpose: str
    participants: int
    status: BookingStatus
    created_at: datetime
    can_cancel: bool
    cancel_refusal: str | None
    cancelled_at: datetime | None
    cancel_reason: str | None
    can_edit: bool
    can_check_in: bool
    check_in_until: time | None
    checked_in_at: datetime | None
    approval_reason: str | None
    decision_reason: str | None
    decided_at: datetime | None
    series_id: str | None

class BookingCancel(BaseModel):
    reason: str | None = Field(default=None, max_length=200, description="Motif, facultatif")

def booking_out(booking: Booking, rules: CancelRules) -> BookingOut:
    start, end = campus_clock.local(booking.start_at), campus_clock.local(booking.end_at)
    refusal = rules.refusal(booking)
    mine = booking.holder_id == rules.user.id
    expected = mine and booking.status == BookingStatus.CONFIRMEE and booking.checked_in_at is None
    until = campus_clock.local(checkin_service.deadline(booking, rules.checkin_delay)).time() if expected else None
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
        can_check_in=mine and checkin_service.refusal(booking, rules.checkin_delay, rules.now) is None,
        check_in_until=until,
        checked_in_at=booking.checked_in_at,
        approval_reason=booking.approval_reason,
        decision_reason=booking.decision_reason,
        decided_at=booking.decided_at,
        series_id=booking.series_id,
    )

class MyBookingsOut(BaseModel):
    upcoming: list[BookingOut]
    past: list[BookingOut]
    cancelled: list[BookingOut]

@router.get("/me", response_model=MyBookingsOut)
def my_bookings(user: Booker, db: Db) -> MyBookingsOut:
    rules = booking_service.cancel_rules(db, user)
    mine = booking_service.list_mine(db, user, rules.now)
    return MyBookingsOut(
        upcoming=[booking_out(booking, rules) for booking in mine.upcoming],
        past=[booking_out(booking, rules) for booking in mine.past],
        cancelled=[booking_out(booking, rules) for booking in mine.cancelled],
    )

@router.post("", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(body: BookingCreate, request: Request, user: Booker, db: Db) -> BookingOut:
    booking = booking_service.create_booking(
        db,
        user,
        body.room_id,
        body.date,
        body.start,
        body.end,
        body.purpose,
        body.participants,
        client_ip(request),
        body.priority,
    )
    return booking_out(booking, booking_service.cancel_rules(db, user))

@router.post("/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(
    booking_id: int, request: Request, user: Canceller, db: Db, body: BookingCancel | None = None
) -> BookingOut:
    reason = body.reason if body else None
    booking = booking_service.cancel_booking(db, user, booking_id, reason, client_ip(request))
    return booking_out(booking, booking_service.cancel_rules(db, user))

@router.post("/{booking_id}/check-in", response_model=BookingOut)
def check_in(booking_id: int, request: Request, user: Booker, db: Db) -> BookingOut:
    booking = checkin_service.check_in(db, user, booking_id, client_ip(request))
    return booking_out(booking, booking_service.cancel_rules(db, user))

@router.patch("/{booking_id}", response_model=BookingOut)
def update_booking(booking_id: int, body: BookingUpdate, request: Request, user: Booker, db: Db) -> BookingOut:
    changes = BookingChanges(
        room_id=body.room_id,
        day=body.date,
        start=body.start,
        end=body.end,
        purpose=body.purpose,
        participants=body.participants,
    )
    booking = booking_service.update_booking(db, user, booking_id, changes, client_ip(request), body.priority)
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

class BookingPageOut(BaseModel):
    items: list[PendingBookingOut]
    total: int
    page: int
    page_size: int


def booking_filters(
    date_from: Annotated[Date | None, Query(description="Réservations de ce jour ou après")] = None,
    date_to: Annotated[Date | None, Query(description="Réservations de ce jour ou avant")] = None,
    room_id: int | None = None,
    holder: Annotated[str | None, Query(max_length=120, description="Nom ou e-mail du titulaire")] = None,
    booking_status: Annotated[list[BookingStatus] | None, Query(alias="status")] = None,
) -> BookingFilters:
    return BookingFilters(
        date_from=date_from, date_to=date_to, room_id=room_id, holder=holder, statuses=booking_status or []
    )


@router.get("", response_model=BookingPageOut)
def all_bookings(
    manager: Manager,
    db: Db,
    filters: Annotated[BookingFilters, Depends(booking_filters)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> BookingPageOut:
    result = booking_list_service.search(db, filters, page, page_size)
    rules = booking_service.cancel_rules(db, manager)
    items = [pending_out(booking, rules) for booking in result.items]
    return BookingPageOut(items=items, total=result.total, page=page, page_size=page_size)


@router.get("/pending", response_model=list[PendingBookingOut])
def pending_bookings(manager: Manager, db: Db) -> list[PendingBookingOut]:
    rules = booking_service.cancel_rules(db, manager)
    return [pending_out(booking, rules) for booking in approval_service.list_pending(db)]

@router.post("/{booking_id}/approve", response_model=PendingBookingOut)
def approve_booking(booking_id: int, request: Request, manager: Manager, db: Db) -> PendingBookingOut:
    booking = approval_service.approve(db, manager, booking_id, client_ip(request))
    return pending_out(booking, booking_service.cancel_rules(db, manager))
    
@router.post("/{booking_id}/reject", response_model=PendingBookingOut)
def reject_booking(booking_id: int, body: RejectIn, request: Request, manager: Manager, db: Db) -> PendingBookingOut:
    booking = approval_service.reject(db, manager, booking_id, body.reason, client_ip(request))
    return pending_out(booking, booking_service.cancel_rules(db, manager))

class SlotOut(BaseModel):
    date: Date
    start: time
    end: time


class OccupiedSlotOut(SlotOut):
    kind: Literal["reservation", "blocage"]
    status: BookingStatus | None
    reason: str | None
    holder: HolderOut | None
    mine: bool
    can_take: bool


class ConflictOut(BaseModel):
    conflict: bool
    occupied: list[OccupiedSlotOut]
    rooms: list[BookingRoomOut]
    slots: list[SlotOut]


def slot_fields(start_at: datetime, end_at: datetime) -> dict:
    start, end = campus_clock.local(start_at), campus_clock.local(end_at)
    return {"date": start.date(), "start": start.time(), "end": end.time()}


@router.get("/conflict", response_model=ConflictOut)
def booking_conflict(
    user: Booker,
    db: Db,
    room_id: int,
    date: Annotated[Date, Query(description="Jour, AAAA-MM-JJ")],
    start: Annotated[time, Query(description="Début, HH:MM")],
    end: Annotated[time, Query(description="Fin, HH:MM")],
    participants: Annotated[int, Query(ge=1, le=1000)] = 1,
    exclude: Annotated[int | None, Query(description="Réservation en cours de modification")] = None,
) -> ConflictOut:
    result = conflict_service.analyse(db, user, room_id, date, start, end, participants, exclude)
    now = campus_clock.now()
    occupied = [
        OccupiedSlotOut(
            **slot_fields(booking.start_at, booking.end_at),
            kind="reservation",
            status=booking.status,
            reason=None,
            holder=HolderOut.model_validate(booking.holder)
            if conflict_service.can_see_holder(user, booking)
            else None,
            mine=booking.holder_id == user.id,
            can_take=priority_service.can_take(user, booking, now),
        )
        for booking in result.bookings
    ]
    occupied += [
        OccupiedSlotOut(
            **slot_fields(blocking.start_at, blocking.end_at),
            kind="blocage",
            status=None,
            reason=blocking.reason,
            holder=None,
            mine=False,
            can_take=False,
        )
        for blocking in result.blockings
    ]
    return ConflictOut(
        conflict=result.exists,
        occupied=occupied,
        rooms=[BookingRoomOut.model_validate(room) for room in result.rooms],
        slots=[SlotOut(**slot_fields(*slot)) for slot in result.slots],
    )


class SeriesIn(BookingIn):
    until: Date = Field(description="Dernière date possible d'une séance, au plus la fin du semestre")

class SeriesCreate(SeriesIn):
    skip_conflicts: bool = Field(default=False, description="Créer la série sans les séances en conflit")

class OccurrenceOut(BaseModel):
    date: Date
    start: time
    end: time
    available: bool
    problem: str | None
    priority: bool

class SeriesPreviewOut(BaseModel):
    occurrences: list[OccurrenceOut]
    free: int
    conflicts: int
    approval_reason: str | None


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
        priority=occurrence.priority,
    )


@router.get("/series/semester", response_model=SemesterOut)
def semester(teacher: Teacher, db: Db) -> SemesterOut:
    return SemesterOut(semester_end=series_service.semester_end(db))


@router.post("/series/preview", response_model=SeriesPreviewOut)
def preview_series(body: SeriesIn, teacher: Teacher, db: Db) -> SeriesPreviewOut:
    plan = series_service.plan_series(
        db, teacher, body.room_id, body.date, body.start, body.end, body.until, body.participants
    )
    db.rollback()
    return SeriesPreviewOut(
        occurrences=[occurrence_out(occurrence) for occurrence in plan.occurrences],
        free=len(plan.free),
        conflicts=len(plan.conflicts),
        approval_reason=plan.approval_reason,
    )


@router.post("/series", response_model=SeriesCreatedOut, status_code=status.HTTP_201_CREATED)
def create_series(body: SeriesCreate, request: Request, teacher: Teacher, db: Db) -> SeriesCreatedOut:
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
    cancelled = series_service.cancel_series(db, user, series_id, client_ip(request))
    return SeriesCancelledOut(cancelled=len(cancelled))
