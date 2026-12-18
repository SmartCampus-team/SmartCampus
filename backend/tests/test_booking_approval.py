"""Valider ou refuser les demandes d'amphithéâtre et hors quota (SC-50 : EF-BOOK-06, RG-07, RG-09)."""

from datetime import time, timedelta

import pytest
from sqlalchemy import select

from src import jobs
from src.models.audit_log import AuditLog
from src.models.booking import Booking, BookingStatus
from src.models.notification import Notification
from src.models.room import RoomType
from src.models.user import Role
from src.services import campus_clock
from src.services.approval_service import AUTO_REFUSAL
from src.services.booking_service import AMPHITHEATRE
from tests.factories import booking_body, headers_for, make_booking, make_booking_at, make_room, open_day
from tests.helpers import auth_header, login, reload_user

URL = "/api/bookings"


@pytest.fixture
def amphi(db):
    return make_room(db, code="AMPHI-A", room_type=RoomType.AMPHITHEATRE, capacity=200)


@pytest.fixture
def room(db):
    return make_room(db, code="A-101", capacity=40)


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def pending(client, amphi, teacher):
    body = booking_body(amphi, open_day(3), "10:00", "12:00", purpose="Conférence", participants=150)
    response = client.post(URL, json=body, headers=teacher)
    assert response.status_code == 201
    return response.json()


def audit(db, action):
    return db.scalars(select(AuditLog).where(AuditLog.action == action)).all()


def test_teacher_amphitheatre_request_is_pending_and_holds_the_slot(client, make_user, amphi, pending):
    assert (pending["status"], pending["approval_reason"]) == ("en_attente", "Amphithéâtre")
    make_user(email="prof2@usms.ac.ma", role=Role.ENSEIGNANT)
    other = auth_header(login(client, "prof2@usms.ac.ma").json()["access_token"])
    body = booking_body(amphi, open_day(3), "11:00", "12:00", participants=50)
    assert client.post(URL, json=body, headers=other).status_code == 409


def test_student_amphitheatre_request_is_refused(client, make_user, amphi):
    student = headers_for(client, make_user, Role.ETUDIANT)
    response = client.post(URL, json=booking_body(amphi, open_day(2), "10:00", "12:00"), headers=student)
    assert (response.status_code, response.json()["detail"]) == (400, AMPHITHEATRE)


def test_pending_request_notifies_the_teacher(db, pending):
    notification = db.scalar(select(Notification).where(Notification.kind == "booking_created"))
    assert notification.title == "Réservation en attente de validation : salle AMPHI-A"
    assert "À valider par le gestionnaire des salles : Amphithéâtre" in notification.body


def test_moving_into_or_out_of_an_amphitheatre(client, room, amphi, teacher):
    booking = client.post(URL, json=booking_body(room, open_day(4), "08:00", "10:00"), headers=teacher).json()
    moved = client.patch(f"{URL}/{booking['id']}", json={"room_id": amphi.id}, headers=teacher).json()
    assert (moved["status"], moved["approval_reason"]) == ("en_attente", "Amphithéâtre")
    back = client.patch(f"{URL}/{booking['id']}", json={"room_id": room.id}, headers=teacher).json()
    assert (back["status"], back["approval_reason"]) == ("confirmee", None)


def test_manager_sees_pending_requests_soonest_first(client, db, amphi, room, manager, pending):
    holder = reload_user(db, "enseignant@usms.ac.ma")
    sooner = make_booking(db, room, holder, open_day(1), time(9), time(10), status=BookingStatus.EN_ATTENTE)
    make_booking(db, room, holder, open_day(2), time(14), time(15))  # confirmée : pas à valider
    body = client.get(f"{URL}/pending", headers=manager).json()
    assert [item["id"] for item in body] == [sooner.id, pending["id"]]
    assert body[1]["holder"] == {"full_name": "Étudiant Test", "email": "enseignant@usms.ac.ma", "role": "enseignant"}
    assert body[1]["approval_reason"] == "Amphithéâtre"


def test_approve(client, db, manager, pending):
    response = client.post(f"{URL}/{pending['id']}/approve", headers=manager)
    assert response.status_code == 200
    assert response.json()["status"] == "confirmee" and response.json()["decided_at"]
    stored = db.get(Booking, pending["id"])
    assert stored.decided_by.email == "gestionnaire@usms.ac.ma"
    [line] = audit(db, "BOOKING_APPROVED")
    assert line.target.startswith(f"réservation {pending['id']} : AMPHI-A")
    again = client.post(f"{URL}/{pending['id']}/approve", headers=manager)
    assert (again.status_code, again.json()["detail"]) == (
        409,
        "Cette demande n'attend plus de décision : elle est « Confirmée ».",
    )
    assert client.get(f"{URL}/pending", headers=manager).json() == []


def test_reject_requires_a_reason_and_frees_the_slot(client, db, amphi, teacher, manager, pending):
    assert client.post(f"{URL}/{pending['id']}/reject", json={"reason": " "}, headers=manager).status_code == 422
    response = client.post(f"{URL}/{pending['id']}/reject", json={"reason": "Amphi réservé aux examens"}, headers=manager)
    assert response.status_code == 200
    assert (response.json()["status"], response.json()["decision_reason"]) == ("refusee", "Amphi réservé aux examens")
    assert "motif : Amphi réservé aux examens" in audit(db, "BOOKING_REJECTED")[0].target
    again = client.post(URL, json=booking_body(amphi, open_day(3), "10:00", "11:00", participants=40), headers=teacher)
    assert again.status_code == 201  # le créneau est libre
    refused = client.get(f"{URL}/me", headers=teacher).json()["cancelled"]
    assert [item["decision_reason"] for item in refused] == ["Amphi réservé aux examens"]


def test_started_request_cannot_be_approved(client, db, room, manager, make_user):
    holder = make_user(email="prof3@usms.ac.ma", role=Role.ENSEIGNANT)
    start = campus_clock.now() - timedelta(minutes=10)
    started = make_booking_at(db, room, holder, start, start + timedelta(hours=1), status=BookingStatus.EN_ATTENTE)
    response = client.post(f"{URL}/{started.id}/approve", headers=manager)
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "Cette demande a déjà commencé : elle ne peut plus être validée.",
    )


def test_unknown_request(client, manager):
    assert client.post(f"{URL}/9999/approve", headers=manager).status_code == 404
    assert client.post(f"{URL}/9999/reject", json={"reason": "Non"}, headers=manager).status_code == 404


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.SCOLARITE, Role.ADMINISTRATEUR, None])
def test_only_the_manager_decides(client, make_user, teacher, pending, role):
    headers = headers_for(client, make_user, role) if role else teacher  # None : l'enseignant demandeur
    assert client.get(f"{URL}/pending", headers=headers).status_code == 403
    assert client.post(f"{URL}/{pending['id']}/approve", headers=headers).status_code == 403
    assert client.post(f"{URL}/{pending['id']}/reject", json={"reason": "Non"}, headers=headers).status_code == 403


def test_undecided_request_is_refused_24_h_before(db, room, make_user):
    holder = make_user(email="prof4@usms.ac.ma", role=Role.ENSEIGNANT)
    now = campus_clock.now()
    late = make_booking_at(db, room, holder, now + timedelta(hours=20), now + timedelta(hours=21), BookingStatus.EN_ATTENTE)
    early = make_booking_at(db, room, holder, now + timedelta(hours=30), now + timedelta(hours=31), BookingStatus.EN_ATTENTE)
    confirmed = make_booking_at(db, room, holder, now + timedelta(hours=10), now + timedelta(hours=11))
    assert jobs.run(db) == {"demandes refusées sans décision": 1, "rappels envoyés": 0}
    db.expire_all()
    stored = db.get(Booking, late.id)
    assert (stored.status, stored.decision_reason) == (BookingStatus.REFUSEE, AUTO_REFUSAL.format(hours=24))
    assert stored.decided_by_id is None and stored.decided_at is not None
    assert db.get(Booking, early.id).status == BookingStatus.EN_ATTENTE
    assert db.get(Booking, confirmed.id).status == BookingStatus.CONFIRMEE
    [line] = audit(db, "BOOKING_AUTO_REJECTED")
    assert line.actor_email == "système (CronJob)"
    assert jobs.run(db)["demandes refusées sans décision"] == 0
