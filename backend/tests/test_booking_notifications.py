"""Confirmer par e-mail la création, la modification et l'annulation d'une réservation (SC-47 : EF-NOTIF-01)."""

import logging

import pytest
from sqlalchemy import select

from src.config import settings
from src.models.booking import Booking, BookingStatus
from src.models.notification import Notification
from src.models.user import Role
from src.services import booking_notices, campus_clock, mail_service
from tests.factories import booking_body, headers_for, make_room, open_day


@pytest.fixture
def room(db):
    return make_room(db, code="A-101", building="Bâtiment A")


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


def book(client, headers, room, day=None, start="10:00", end="12:00"):
    response = client.post("/api/bookings", json=booking_body(room, day or open_day(3), start, end), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def notifications(db, kind):
    return db.scalars(select(Notification).where(Notification.kind == kind)).all()


def test_creation_mail_has_room_date_hours_and_status(client, db, room, teacher):
    day = open_day(3)
    book(client, teacher, room, day)
    [mail] = mail_service.OUTBOX
    assert mail.to == "enseignant@usms.ac.ma"
    assert mail.subject == "Réservation confirmée : salle A-101"
    expected_day = f"{booking_notices.DAYS[day.weekday()]} {day:%d/%m/%Y}, 10:00 – 12:00"
    for line in ("Salle : A-101 (Bâtiment A)", f"Date et horaires : {expected_day}", "Statut : Confirmée"):
        assert line in mail.body
    [notification] = notifications(db, "booking_created")
    assert (notification.title, notification.link) == (mail.subject, "/reservations")


def test_update_mail_gives_the_old_and_new_slot(client, db, room, teacher):
    booking = book(client, teacher, room)
    mail_service.OUTBOX.clear()
    assert client.patch(f"/api/bookings/{booking['id']}", json={"start": "14:00", "end": "16:00"}, headers=teacher)
    [mail] = mail_service.OUTBOX
    assert mail.subject == "Réservation modifiée : salle A-101"
    assert "avant : A-101" in mail.body and "10:00–12:00" in mail.body and "14:00 – 16:00" in mail.body
    assert len(notifications(db, "booking_updated")) == 1


def test_cancel_by_holder(client, db, room, teacher):
    booking = book(client, teacher, room)
    mail_service.OUTBOX.clear()
    client.post(f"/api/bookings/{booking['id']}/cancel", json={"reason": "Cours déplacé"}, headers=teacher)
    [mail] = mail_service.OUTBOX
    assert mail.subject == "Réservation annulée : salle A-101"
    assert "Vous avez annulé" in mail.body and "Statut : Annulée" in mail.body
    assert "Motif de l'annulation : Cours déplacé" in mail.body
    [notification] = notifications(db, "booking_cancelled")
    assert notification.link == "/reservations?onglet=annulees"


def test_cancel_by_manager_warns_the_holder(client, room, teacher, manager):
    booking = book(client, teacher, room)
    mail_service.OUTBOX.clear()
    client.post(f"/api/bookings/{booking['id']}/cancel", json={}, headers=manager)
    [mail] = mail_service.OUTBOX
    assert mail.to == "enseignant@usms.ac.ma"
    assert "Le gestionnaire des salles a annulé" in mail.body and "Motif de l'annulation" not in mail.body


def test_refused_action_sends_nothing(client, room, teacher):
    book(client, teacher, room)
    mail_service.OUTBOX.clear()
    response = client.post("/api/bookings", json=booking_body(room, open_day(3), "10:00", "12:00"), headers=teacher)
    assert response.status_code == 409
    assert mail_service.OUTBOX == []


def test_smtp_failure_does_not_cancel_the_booking(client, db, room, teacher, monkeypatch, caplog):
    monkeypatch.setattr(settings, "mail_backend", "smtp")
    monkeypatch.setattr(settings, "smtp_port", 1)  # serveur SMTP injoignable
    with caplog.at_level(logging.ERROR):
        booking = book(client, teacher, room)
    assert db.get(Booking, booking["id"]).status == BookingStatus.CONFIRMEE
    assert len(notifications(db, "booking_created")) == 1  # la notification reste dans l'application
    assert "non envoyée par e-mail à enseignant@usms.ac.ma" in caplog.text


def test_when_uses_campus_time(db, room, make_user):
    holder = make_user(email="prof@usms.ac.ma", role=Role.ENSEIGNANT)
    day = open_day(2)
    booking = Booking(
        room=room,
        holder=holder,
        start_at=campus_clock.at(day, campus_clock.opening_time()),
        end_at=campus_clock.at(day, campus_clock.closing_time()),
        purpose="Journée",
        participants=5,
    )
    assert booking_notices.when(booking).endswith("08:00 – 20:00")
