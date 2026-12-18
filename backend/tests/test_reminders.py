"""Envoyer un rappel 1 h avant une réservation (SC-48 : EF-NOTIF-02)."""

import threading
from datetime import timedelta

import pytest
from sqlalchemy import select

from src import jobs
from src.database import SessionLocal
from src.models.booking import Booking, BookingStatus
from src.models.notification import Notification
from src.models.user import Role
from src.services import campus_clock, mail_service
from tests.factories import make_booking_at, make_room


@pytest.fixture
def room(db):
    return make_room(db, code="B-201")


@pytest.fixture
def holder(make_user):
    return make_user(email="prof@usms.ac.ma", role=Role.ENSEIGNANT)


def booking_in(db, room, holder, minutes, status=BookingStatus.CONFIRMEE):
    start = campus_clock.now() + timedelta(minutes=minutes)
    return make_booking_at(db, room, holder, start, start + timedelta(minutes=15), status=status)


def test_confirmed_booking_starting_within_the_hour_is_reminded(db, room, holder):
    booking = booking_in(db, room, holder, 45)
    assert jobs.send_reminders(db) == 1
    [mail] = mail_service.OUTBOX
    assert mail.to == "prof@usms.ac.ma"
    assert mail.subject == "Rappel : votre réservation en salle B-201 commence dans 1 h"
    [notification] = db.scalars(select(Notification)).all()
    assert (notification.kind, notification.link) == ("booking_reminder", "/reservations")
    db.expire_all()
    assert db.get(Booking, booking.id).reminder_sent_at is not None


def test_only_one_reminder_even_if_the_script_runs_again(db, room, holder):
    booking_in(db, room, holder, 30)
    assert jobs.send_reminders(db) == 1
    assert jobs.send_reminders(db) == 0
    assert len(mail_service.OUTBOX) == 1


@pytest.mark.parametrize("status", [BookingStatus.ANNULEE, BookingStatus.EN_ATTENTE, BookingStatus.REFUSEE])
def test_not_confirmed_gets_no_reminder(db, room, holder, status):
    booking_in(db, room, holder, 30, status=status)
    assert jobs.send_reminders(db) == 0
    assert mail_service.OUTBOX == []


@pytest.mark.parametrize("minutes", [61, 180, -10])
def test_too_far_or_already_started(db, room, holder, minutes):
    booking_in(db, room, holder, minutes)
    assert jobs.send_reminders(db) == 0


def test_cancelled_after_the_reminder_is_not_reminded_again(db, room, holder):
    booking = booking_in(db, room, holder, 50)
    jobs.send_reminders(db)
    booking.status = BookingStatus.ANNULEE
    db.commit()
    assert jobs.send_reminders(db) == 0


def test_two_scripts_at_the_same_time_send_one_reminder(db, room, holder):
    for minutes in (20, 40):
        booking_in(db, room, holder, minutes)
    counts: list[int] = []
    barrier = threading.Barrier(2)

    def run() -> None:
        with SessionLocal() as session:
            barrier.wait()
            counts.append(jobs.send_reminders(session))

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sum(counts) == 2
    assert sorted(mail.subject for mail in mail_service.OUTBOX) == [
        "Rappel : votre réservation en salle B-201 commence dans 1 h"
    ] * 2


def test_main_prints_what_was_done(db, room, holder, capsys):
    booking_in(db, room, holder, 10)
    jobs.main()
    assert "rappels envoyés : 1" in capsys.readouterr().out


def test_other_lead_time(db, room, holder, monkeypatch):
    monkeypatch.setattr(jobs.settings, "reminder_minutes", 30)
    booking_in(db, room, holder, 20)
    jobs.send_reminders(db)
    assert mail_service.OUTBOX[0].subject.endswith("commence dans 30 min")
