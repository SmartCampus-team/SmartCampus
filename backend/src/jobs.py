from datetime import datetime, timedelta
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from src.config import settings
from src.database import SessionLocal
from src.models.booking import Booking, BookingStatus
from src.services import approval_service, booking_notices, campus_clock, checkin_service


def send_reminders(db: Session, now: datetime | None = None) -> int:
    now = now or campus_clock.now()
    soon = now + timedelta(minutes=settings.reminder_minutes)
    due = db.scalars(
        select(Booking)
        .where(
            Booking.status == BookingStatus.CONFIRMEE,
            Booking.reminder_sent_at.is_(None),
            Booking.start_at > now,
            Booking.start_at <= soon,
        )
        .options(selectinload(Booking.room), selectinload(Booking.holder))
        .order_by(Booking.start_at)
        .with_for_update(skip_locked=True, of=Booking)
    ).all()
    for booking in due:
        booking_notices.reminder(db, booking, settings.reminder_minutes)
        booking.reminder_sent_at = now
    db.commit()
    return len(due)


def run(db: Session, now: datetime | None = None) -> dict[str, int]:
    return {
        "demandes refusées sans décision": approval_service.refuse_undecided(db, now),
        "salles libérées sans présence": checkin_service.release_no_shows(db, now),
        "rappels envoyés": send_reminders(db, now),
    }


def main() -> None:
    with SessionLocal() as db:
        for label, count in run(db).items():
            print(f"{label} : {count}")


if __name__ == "__main__":
    main()
