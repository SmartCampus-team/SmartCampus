"""Tableaux de bord (SC-61 : EF-ADMIN-03, RG-06).

GET /api/stats/occupation : taux d'occupation par salle, par bâtiment et par semaine, classement des
salles les plus demandées et taux de non-présentation (« non disponible » tant que SC-10 n'est pas livré).
Réservé au gestionnaire des salles.
"""

from collections import defaultdict
from datetime import date as Date
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.database import get_db
from src.models.room import RoomType
from src.models.user import Role, User
from src.services import stats_service
from src.services.stats_service import Occupation, rate

router = APIRouter(prefix="/api/stats", tags=["stats"])

Manager = Annotated[User, Depends(require_roles(Role.GESTIONNAIRE))]
Db = Annotated[Session, Depends(get_db)]


class WeekOut(BaseModel):
    week_start: Date  # lundi
    booked_hours: float
    rate: float  # 0 à 1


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
    weekly_rates: list[float]  # même ordre que « weeks »


class NoShowOut(BaseModel):
    available: bool
    rate: float | None
    message: str | None


class OccupationOut(BaseModel):
    period_start: Date  # lundi de la première semaine
    period_end: Date  # samedi de la dernière semaine
    hours_per_room_week: int  # 72
    room_count: int
    booked_hours: float
    available_hours: int
    rate: float
    weeks: list[WeekOut]
    buildings: list[BuildingOut]
    rooms: list[RoomStatOut]  # la plus demandée d'abord
    building: str | None  # filtre appliqué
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
        no_show=NoShowOut(available=False, rate=None, message=stats_service.NO_SHOW_UNAVAILABLE),
    )


@router.get("/occupation", response_model=OccupationOut)
def occupation(
    _: Manager,
    db: Db,
    start: Annotated[Date | None, Query(description="Un jour de la première semaine (AAAA-MM-JJ)")] = None,
    weeks: Annotated[int, Query(ge=1, le=stats_service.MAX_WEEKS)] = 4,
    building: Annotated[str | None, Query(max_length=100)] = None,
) -> OccupationOut:
    """Occupation sur `weeks` semaines (lundi-samedi) ; par défaut la semaine en cours et les 3 précédentes."""
    return occupation_out(stats_service.occupation(db, start, weeks, building or None))
