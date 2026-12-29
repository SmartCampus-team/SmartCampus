
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
from src.config import settings

def campus_tz() -> ZoneInfo:
    return ZoneInfo(settings.campus_timezone)


def now() -> datetime:
    return datetime.now(campus_tz())


def today() -> date:
    return now().date()


def at(day: date, moment: time) -> datetime:
    return datetime.combine(day, moment, tzinfo=campus_tz())


def local(moment: datetime) -> datetime:
    return moment.astimezone(campus_tz())


def opening_time() -> time:
    return time(settings.opening_hour)


def closing_time() -> time:
    return time(settings.closing_hour)


def is_open_day(day: date) -> bool:
    return day.weekday() < 6


def next_open_day(day: date) -> date:
    while not is_open_day(day):
        day += timedelta(days=1)
    return day
