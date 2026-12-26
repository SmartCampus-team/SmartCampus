from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from src.models.admin_request import AdminRequest, RequestStatus
from src.services import campus_clock, setting_service
from src.services.setting_service import SettingKey

WORKING_WEEKDAYS = range(5)


def is_working_day(day: date) -> bool:
    return day.weekday() in WORKING_WEEKDAYS


def alert_days(db: Session) -> int:
    return setting_service.get_int(db, SettingKey.REQUEST_ALERT_WORKING_DAYS)


def limit_day(today: date, days: int) -> date:
    day, remaining = today, days + 1
    while True:
        if is_working_day(day):
            remaining -= 1
            if remaining == 0:
                return day
        day -= timedelta(days=1)


def late_before(db: Session, now: datetime | None = None) -> datetime:
    today = campus_clock.local(now or campus_clock.now()).date()
    return campus_clock.at(limit_day(today, alert_days(db)), time(0))


def is_late(request: AdminRequest, limit: datetime) -> bool:
    return request.status == RequestStatus.EN_ATTENTE and request.created_at < limit
