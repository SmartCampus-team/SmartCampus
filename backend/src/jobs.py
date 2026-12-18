"""Tâches planifiées de SmartCampus, lancées par le CronJob Kubernetes (k8s/cronjob.yaml).

    python -m src.jobs

Jamais par un planificateur dans l'API : avec plusieurs réplicas, chacun enverrait les mêmes
messages. Le script fait son travail puis s'arrête ; le CronJob le relance toutes les 5 minutes.

SC-48 (EF-NOTIF-02) : rappel 1 h avant chaque réservation confirmée. L'indicateur reminder_sent_at
garantit un seul rappel par réservation, même si le script tourne plusieurs fois ou en même temps
(les réservations sont verrouillées, et celles déjà verrouillées sont laissées à l'autre exécution).

SC-50 (RG-09) : une demande d'amphithéâtre ou hors quota sans décision 24 h avant son début est
refusée automatiquement.
"""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from src.config import settings
from src.database import SessionLocal
from src.models.booking import Booking, BookingStatus
from src.services import approval_service, booking_notices, campus_clock


def send_reminders(db: Session, now: datetime | None = None) -> int:
    """Rappelle les réservations confirmées qui commencent dans l'heure ; renvoie le nombre de rappels."""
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
    """Toutes les tâches, dans l'ordre ; renvoie ce que chacune a fait."""
    return {
        "demandes refusées sans décision": approval_service.refuse_undecided(db, now),
        "rappels envoyés": send_reminders(db, now),
    }


def main() -> None:
    with SessionLocal() as db:
        for label, count in run(db).items():
            print(f"{label} : {count}")


if __name__ == "__main__":
    main()
