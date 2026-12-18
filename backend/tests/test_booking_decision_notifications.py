"""Informer le demandeur de la décision du gestionnaire (SC-51 : EF-NOTIF-03, RG-09)."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from src import jobs
from src.models.booking import BookingStatus
from src.models.notification import Notification
from src.models.room import RoomType
from src.models.user import Role
from src.services import campus_clock, mail_service
from tests.factories import booking_body, headers_for, make_booking_at, make_room, open_day


@pytest.fixture
def amphi(db):
    return make_room(db, code="AMPHI-A", room_type=RoomType.AMPHITHEATRE, capacity=200)


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def pending(client, amphi, teacher):
    body = booking_body(amphi, open_day(3), "10:00", "12:00", purpose="Conférence", participants=150)
    booking = client.post("/api/bookings", json=body, headers=teacher).json()
    mail_service.OUTBOX.clear()
    return booking


def decision(db):
    return db.scalar(select(Notification).where(Notification.kind == "booking_decision"))


def test_approval_is_announced(client, db, manager, pending):
    client.post(f"/api/bookings/{pending['id']}/approve", headers=manager)
    [mail] = mail_service.OUTBOX
    assert (mail.to, mail.subject) == ("enseignant@usms.ac.ma", "Demande validée : salle AMPHI-A")
    assert "a validé votre demande" in mail.body and "Statut : Confirmée" in mail.body
    assert decision(db).link == "/reservations"


def test_refusal_gives_the_reason(client, db, manager, pending):
    client.post(f"/api/bookings/{pending['id']}/reject", json={"reason": "Examens ce jour-là"}, headers=manager)
    [mail] = mail_service.OUTBOX
    assert mail.subject == "Demande refusée : salle AMPHI-A"
    assert "Le gestionnaire des salles a refusé" in mail.body and "Motif du refus : Examens ce jour-là" in mail.body
    assert decision(db).link == "/reservations?onglet=annulees"


def test_automatic_refusal_is_announced(db, amphi, make_user):
    holder = make_user(email="prof@usms.ac.ma", role=Role.ENSEIGNANT)
    start = campus_clock.now() + timedelta(hours=5)
    make_booking_at(db, amphi, holder, start, start + timedelta(hours=1), status=BookingStatus.EN_ATTENTE)
    jobs.run(db)
    [mail] = mail_service.OUTBOX
    assert mail.to == "prof@usms.ac.ma"
    assert "Faute de décision, SmartCampus a refusé" in mail.body
    assert "Motif du refus : Refus automatique : aucune décision 24 h avant le début." in mail.body


def test_refused_decision_sends_nothing(client, manager, pending):
    client.post(f"/api/bookings/{pending['id']}/approve", headers=manager)
    mail_service.OUTBOX.clear()
    assert client.post(f"/api/bookings/{pending['id']}/reject", json={"reason": "Trop tard"}, headers=manager).status_code == 409
    assert mail_service.OUTBOX == []
