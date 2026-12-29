from datetime import date as Date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.api.routes.bookings import booking_filters
from src.database import get_db
from src.models.user import Role, User
from src.services import campus_clock, export_service, stats_service
from src.services.booking_list_service import BookingFilters

router = APIRouter(prefix="/api/exports", tags=["exports"])

Manager = Annotated[User, Depends(require_roles(Role.GESTIONNAIRE))]
Db = Annotated[Session, Depends(get_db)]


def csv_response(content: bytes, name: str) -> Response:
    filename = f"{name}-{campus_clock.today():%Y-%m-%d}.csv"
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "private, no-store"},
    )


@router.get("/bookings", response_class=Response)
def export_bookings(_: Manager, db: Db, filters: Annotated[BookingFilters, Depends(booking_filters)]) -> Response:
    return csv_response(export_service.bookings_csv(db, filters), "reservations")


@router.get("/occupation", response_class=Response)
def export_occupation(
    _: Manager,
    db: Db,
    start: Annotated[Date | None, Query(description="Un jour de la première semaine (AAAA-MM-JJ)")] = None,
    weeks: Annotated[int, Query(ge=1, le=stats_service.MAX_WEEKS)] = 4,
    building: Annotated[str | None, Query(max_length=100)] = None,
) -> Response:
    result = stats_service.occupation(db, start, weeks, building or None)
    return csv_response(export_service.occupation_csv(result), "occupation")
