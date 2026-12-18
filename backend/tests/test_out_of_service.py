"""Mettre une salle hors service et la remettre en service (SC-53 : EF-ROOM-07, RG-10)."""

from datetime import time, timedelta

import pytest
from sqlalchemy import select

from src.models.audit_log import AuditLog
from src.models.booking import Booking, BookingStatus
from src.models.room import Room, RoomStatus
from src.models.user import Role
from src.services import campus_clock
from tests.factories import booking_body, headers_for, make_booking, make_booking_at, make_room, open_day

URL = "/api/rooms"
REASON = "Panne du vidéoprojecteur"


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def holder(db, teacher):
    from tests.helpers import reload_user

    return reload_user(db, "enseignant@usms.ac.ma")


@pytest.fixture
def room(db):
    return make_room(db, code="A-102")


def out(client, headers, room_id, reason=REASON):
    return client.post(f"{URL}/{room_id}/out-of-service", json={"reason": reason}, headers=headers)


def back(client, headers, room_id):
    return client.post(f"{URL}/{room_id}/back-in-service", headers=headers)


def test_out_of_service_cancels_future_bookings_with_the_reason(client, db, manager, room, holder):
    day = open_day(2)
    confirmed = make_booking(db, room, holder, day, time(10), time(12))
    pending = make_booking(db, room, holder, day, time(14), time(16), status=BookingStatus.EN_ATTENTE)
    past_start = campus_clock.now() - timedelta(days=3)
    past = make_booking_at(db, room, holder, past_start, past_start + timedelta(hours=1))
    other_room = make_room(db, code="A-101")
    elsewhere = make_booking(db, other_room, holder, day, time(10), time(12))

    response = out(client, manager, room.id)
    assert response.status_code == 200
    body = response.json()
    assert (body["room"]["status"], body["room"]["status_reason"], body["cancelled_bookings"]) == (
        "hors_service",
        REASON,
        2,
    )
    db.expire_all()
    for booking in (confirmed, pending):
        stored = db.get(Booking, booking.id)
        assert (stored.status, stored.cancel_reason) == (BookingStatus.ANNULEE, f"Salle hors service : {REASON}")
        assert stored.cancelled_at is not None
    assert db.get(Booking, past.id).status == BookingStatus.CONFIRMEE  # terminée : inchangée
    assert db.get(Booking, elsewhere.id).status == BookingStatus.CONFIRMEE


def test_room_disappears_from_the_search_and_cannot_be_booked(client, manager, teacher, room):
    day = open_day(2)
    out(client, manager, room.id)
    params = {"date": day.isoformat(), "start": "10:00", "end": "12:00"}
    codes = [item["code"] for item in client.get(f"{URL}/available", params=params, headers=teacher).json()["rooms"]]
    assert "A-102" not in codes
    response = client.post("/api/bookings", json=booking_body(room, day, "10:00", "12:00"), headers=teacher)
    assert response.status_code == 409


def test_each_change_is_written_in_the_audit_log(client, db, manager, room, holder):
    make_booking(db, room, holder, open_day(2), time(10), time(12))
    out(client, manager, room.id)
    back(client, manager, room.id)
    actions = db.scalars(select(AuditLog.action).order_by(AuditLog.id)).all()
    assert actions[-3:] == ["BOOKING_CANCELLED", "ROOM_OUT_OF_SERVICE", "ROOM_BACK_IN_SERVICE"]
    line = db.scalar(select(AuditLog).where(AuditLog.action == "ROOM_OUT_OF_SERVICE"))
    assert line.target == f"A-102 : {REASON} ; 1 réservation annulée"
    assert line.actor_email == "gestionnaire@usms.ac.ma"


def test_back_in_service_makes_it_bookable_without_restoring_bookings(client, db, manager, teacher, room, holder):
    day = open_day(2)
    cancelled = make_booking(db, room, holder, day, time(10), time(12))
    out(client, manager, room.id)
    response = back(client, manager, room.id)
    assert response.status_code == 200
    assert (response.json()["status"], response.json()["status_reason"]) == ("active", None)
    db.expire_all()
    assert db.get(Booking, cancelled.id).status == BookingStatus.ANNULEE
    created = client.post("/api/bookings", json=booking_body(room, day, "14:00", "16:00"), headers=teacher)
    assert created.status_code == 201


def test_twice_is_refused(client, manager, room):
    assert out(client, manager, room.id).status_code == 200
    assert out(client, manager, room.id).json()["detail"] == "La salle A-102 est déjà hors service."
    assert back(client, manager, room.id).status_code == 200
    response = back(client, manager, room.id)
    assert (response.status_code, response.json()["detail"]) == (409, "La salle A-102 est déjà en service.")


def test_archived_or_unknown_room(client, db, manager):
    archived = make_room(db, code="D-001", status=RoomStatus.ARCHIVEE)
    assert out(client, manager, archived.id).status_code == 404
    assert back(client, manager, 9999).status_code == 404


def test_reason_is_required(client, manager, room):
    assert out(client, manager, room.id, reason="").status_code == 422


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.ADMINISTRATEUR])
def test_only_the_manager(client, db, make_user, room, role):
    headers = headers_for(client, make_user, role)
    assert out(client, headers, room.id).status_code == 403
    assert back(client, headers, room.id).status_code == 403
    assert db.get(Room, room.id).status == RoomStatus.ACTIVE
