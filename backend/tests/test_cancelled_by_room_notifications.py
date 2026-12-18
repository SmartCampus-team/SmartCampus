"""Prévenir les titulaires d'une réservation annulée par blocage ou mise hors service (SC-54 : EF-NOTIF-04, RG-10)."""

from datetime import time
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select

from src.models.notification import Notification
from src.models.user import Role
from src.services import mail_service
from tests.factories import headers_for, make_booking, make_room, open_day


@pytest.fixture
def room(db):
    return make_room(db, code="B-201", capacity=24)


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def teacher(make_user):
    return make_user(email="prof@usms.ac.ma", role=Role.ENSEIGNANT)


@pytest.fixture
def student(make_user):
    return make_user(email="etudiant@usms.ac.ma")


def block(client, headers, room, day, start, end, reason):
    body = {"start_date": day.isoformat(), "start_time": start, "end_date": day.isoformat(), "end_time": end}
    return client.post(f"/api/rooms/{room.id}/blockings", json={**body, "reason": reason}, headers=headers)


def test_blocking_warns_each_holder_with_the_reason(client, db, room, manager, teacher, student):
    day = open_day(2)
    make_booking(db, room, teacher, day, time(9), time(10))
    make_booking(db, room, student, day, time(10), time(11), participants=3)
    make_booking(db, room, student, day, time(15), time(16))  # hors de la période : pas de message
    mail_service.OUTBOX.clear()

    assert block(client, manager, room, day, "08:00", "12:00", "Examen de réseaux").status_code == 201
    assert sorted(mail.to for mail in mail_service.OUTBOX) == ["etudiant@usms.ac.ma", "prof@usms.ac.ma"]
    mail = next(mail for mail in mail_service.OUTBOX if mail.to == "prof@usms.ac.ma")
    assert mail.subject == "Réservation annulée : salle B-201 bloquée"
    assert "Motif : Examen de réseaux" in mail.body and "Statut : Annulée" in mail.body
    kinds = db.scalars(select(Notification.kind)).all()
    assert kinds == ["booking_cancelled_room", "booking_cancelled_room"]


def test_link_opens_the_search_on_the_same_slot(client, db, room, manager, student):
    day = open_day(2)
    make_booking(db, room, student, day, time(10), time(11, 30), participants=3)
    block(client, manager, room, day, "08:00", "20:00", "Maintenance")
    notification = db.scalar(select(Notification))
    link = urlsplit(notification.link)
    assert link.path == "/salles"
    assert parse_qs(link.query) == {
        "date": [day.isoformat()],
        "debut": ["10:00"],
        "fin": ["11:30"],
        "participants": ["3"],
    }
    assert f"/#/salles?date={day.isoformat()}&debut=10%3A00" in mail_service.OUTBOX[-1].body


def test_out_of_service_warns_the_holders(client, db, room, manager, teacher):
    make_booking(db, room, teacher, open_day(3), time(14), time(16))
    mail_service.OUTBOX.clear()
    response = client.post(f"/api/rooms/{room.id}/out-of-service", json={"reason": "Fuite d'eau"}, headers=manager)
    assert response.status_code == 200
    [mail] = mail_service.OUTBOX
    assert (mail.to, mail.subject) == ("prof@usms.ac.ma", "Réservation annulée : salle B-201 mise hors service")
    assert "Motif : Fuite d'eau" in mail.body
    assert db.scalar(select(Notification)).link.startswith("/salles?date=")


def test_nothing_cancelled_nothing_sent(client, room, manager):
    assert block(client, manager, room, open_day(2), "08:00", "10:00", "Examen").status_code == 201
    assert client.post(f"/api/rooms/{room.id}/out-of-service", json={"reason": "Travaux"}, headers=manager)
    assert mail_service.OUTBOX == []
