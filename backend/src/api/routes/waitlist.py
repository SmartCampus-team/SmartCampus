from datetime import date as Date
from datetime import datetime, time
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.api.routes.bookings import BookingRoomOut
from src.database import get_db
from src.models.user import User
from src.models.waitlist import WaitlistEntry
from src.services import campus_clock, waitlist_service
from src.services.booking_service import BOOKING_ROLES

router = APIRouter(prefix="/api/waitlist", tags=["waitlist"])

Booker = Annotated[User, Depends(require_roles(*BOOKING_ROLES))]
Db = Annotated[Session, Depends(get_db)]


class WaitlistIn(BaseModel):
    room_id: int
    date: Date
    start: time
    end: time


class WaitlistOut(BaseModel):
    id: int
    room: BookingRoomOut
    date: Date
    start: time
    end: time
    notified_at: datetime | None


def entry_out(entry: WaitlistEntry) -> WaitlistOut:
    start, end = campus_clock.local(entry.start_at), campus_clock.local(entry.end_at)
    return WaitlistOut(
        id=entry.id,
        room=BookingRoomOut.model_validate(entry.room),
        date=start.date(),
        start=start.time(),
        end=end.time(),
        notified_at=entry.notified_at,
    )


@router.get("/me", response_model=list[WaitlistOut])
def my_waitlist(user: Booker, db: Db) -> list[WaitlistOut]:
    return [entry_out(entry) for entry in waitlist_service.list_mine(db, user)]


@router.post("", response_model=WaitlistOut, status_code=status.HTTP_201_CREATED)
def join_waitlist(body: WaitlistIn, user: Booker, db: Db) -> WaitlistOut:
    return entry_out(waitlist_service.join(db, user, body.room_id, body.date, body.start, body.end))


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def leave_waitlist(entry_id: int, user: Booker, db: Db) -> Response:
    waitlist_service.leave(db, user, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
