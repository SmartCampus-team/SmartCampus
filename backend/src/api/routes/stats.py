from collections import defaultdict
from datetime import date as Date
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.api.routes.requests import RequestListItemOut, list_item
from src.database import get_db
from src.models.admin_request import RequestStatus, RequestType
from src.models.room import RoomType
from src.models.user import Role, User
from src.services import stats_service
from src.services.request_service import RequestFilters
from src.services.stats_service import Occupation, rate

router = APIRouter(prefix="/api/stats", tags=["stats"])

Manager = Annotated[User, Depends(require_roles(Role.GESTIONNAIRE))]
Registrar = Annotated[User, Depends(require_roles(Role.SCOLARITE))]
Db = Annotated[Session, Depends(get_db)]

class WeekOut(BaseModel):
    week_start: Date  
    booked_hours: float
    rate: float  

class BuildingOut(BaseModel):
    building: str
    rooms: int
    booked_hours: float
    rate: float

class RoomStatOut(BaseModel):
    room_id: int
    code: str
    building: str
    room_type: RoomType
    bookings: int
    booked_hours: float
    rate: float
    weekly_rates: list[float]  

class NoShowOut(BaseModel):
    available: bool
    rate: float | None
    message: str | None
    no_shows: int
    started: int

class OccupationOut(BaseModel):
    period_start: Date  
    period_end: Date  
    hours_per_room_week: int  
    room_count: int
    booked_hours: float
    available_hours: int
    rate: float
    weeks: list[WeekOut]
    buildings: list[BuildingOut]
    rooms: list[RoomStatOut]  
    building: str | None  
    building_options: list[str]
    no_show: NoShowOut

def occupation_out(result: Occupation) -> OccupationOut:
    per_week = stats_service.hours_per_room_week()
    week_count = len(result.weeks)
    room_count = len(result.rooms)
    booked = round(sum(item.booked_hours for item in result.rooms), 2)
    weeks = [
        WeekOut(
            week_start=monday,
            booked_hours=round(sum(item.weeks[index] for item in result.rooms), 2),
            rate=rate(sum(item.weeks[index] for item in result.rooms), per_week * room_count),
        )
        for index, monday in enumerate(result.weeks)
    ]
    by_building: dict[str, list] = defaultdict(list)
    for item in result.rooms:
        by_building[item.room.building].append(item)
    buildings = [
        BuildingOut(
            building=name,
            rooms=len(items),
            booked_hours=round(sum(item.booked_hours for item in items), 2),
            rate=rate(sum(item.booked_hours for item in items), per_week * week_count * len(items)),
        )
        for name, items in by_building.items()
    ]
    buildings.sort(key=lambda item: (-item.rate, item.building))
    rooms = [
        RoomStatOut(
            room_id=item.room.id,
            code=item.room.code,
            building=item.room.building,
            room_type=item.room.room_type,
            bookings=item.bookings,
            booked_hours=item.booked_hours,
            rate=rate(item.booked_hours, per_week * week_count),
            weekly_rates=[rate(hours, per_week) for hours in item.weeks],
        )
        for item in result.rooms
    ]
    return OccupationOut(
        period_start=result.weeks[0],
        period_end=result.weeks[-1] + timedelta(days=5),
        hours_per_room_week=per_week,
        room_count=room_count,
        booked_hours=booked,
        available_hours=per_week * week_count * room_count,
        rate=rate(booked, per_week * week_count * room_count),
        weeks=weeks,
        buildings=buildings,
        rooms=rooms,
        building=result.building,
        building_options=result.buildings,
        no_show=NoShowOut(
            available=result.started > 0,
            rate=rate(result.no_shows, result.started) if result.started else None,
            message=None if result.started else stats_service.NO_SHOW_EMPTY,
            no_shows=result.no_shows,
            started=result.started,
        ),
    )

@router.get("/occupation", response_model=OccupationOut)
def occupation(
    _: Manager,
    db: Db,
    start: Annotated[Date | None, Query(description="Un jour de la première semaine (AAAA-MM-JJ)")] = None,
    weeks: Annotated[int, Query(ge=1, le=stats_service.MAX_WEEKS)] = 4,
    building: Annotated[str | None, Query(max_length=100)] = None,
) -> OccupationOut:
    return occupation_out(stats_service.occupation(db, start, weeks, building or None))

class StatusCountOut(BaseModel):
    status: RequestStatus
    count: int

class TypeCountOut(BaseModel):
    request_type: RequestType
    count: int

class RequestStatsOut(BaseModel):
    total: int
    by_status: list[StatusCountOut]  
    by_type: list[TypeCountOut] 
    decided: int 
    average_processing_days: float | None  
    recent: list[RequestListItemOut]
    late: int
    late_days: int

@router.get("/requests", response_model=RequestStatsOut)
def request_stats(
    _: Registrar,
    db: Db,
    date_from: Annotated[Date | None, Query(description="Déposées ce jour ou après")] = None,
    date_to: Annotated[Date | None, Query(description="Déposées ce jour ou avant")] = None,
    request_status: Annotated[RequestStatus | None, Query(alias="status")] = None,
    request_type: Annotated[RequestType | None, Query(alias="type")] = None,
    email: Annotated[str | None, Query(max_length=120, description="Partie de l'e-mail de l'étudiant")] = None,
) -> RequestStatsOut:
    filters = RequestFilters(status=request_status, request_type=request_type, date_from=date_from, date_to=date_to)
    result = stats_service.request_stats(db, filters, email)
    by_type = sorted(result.by_type.items(), key=lambda item: (-item[1], item[0].value))
    return RequestStatsOut(
        total=result.total,
        by_status=[StatusCountOut(status=status, count=count) for status, count in result.by_status.items()],
        by_type=[TypeCountOut(request_type=request_type, count=count) for request_type, count in by_type],
        decided=result.decided,
        average_processing_days=result.average_days,
        recent=[list_item(item, result.late_before) for item in result.recent],
        late=result.late,
        late_days=result.late_days,
    )
