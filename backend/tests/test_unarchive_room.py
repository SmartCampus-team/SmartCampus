import pytest
from sqlalchemy import select

from src.models.audit_log import AuditLog
from src.models.room import RoomStatus
from src.models.user import Role
from tests.factories import booking_body, headers_for, make_room, open_day


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


def unarchive(client, headers, room_id):
    return client.post(f"/api/rooms/{room_id}/unarchive", headers=headers)


def test_unarchived_room_is_listed_and_bookable_again(client, db, manager, make_user):
    room = make_room(db, code="D-001", status=RoomStatus.ARCHIVEE)
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    assert client.get("/api/rooms", headers=teacher).json() == []

    response = unarchive(client, manager, room.id)
    assert (response.status_code, response.json()["status"]) == (200, "active")
    assert [item["code"] for item in client.get("/api/rooms", headers=teacher).json()] == ["D-001"]
    body = booking_body(room, open_day(2), "10:00", "11:00")
    assert client.post("/api/bookings", json=body, headers=teacher).status_code == 201


def test_unarchive_is_audited(client, db, manager):
    room = make_room(db, code="D-001", status=RoomStatus.ARCHIVEE)
    unarchive(client, manager, room.id)
    line = db.scalar(select(AuditLog).where(AuditLog.action == "ROOM_UNARCHIVED"))
    assert (line.target, line.actor_email) == ("D-001", "gestionnaire@usms.ac.ma")


def test_room_archived_while_out_of_service_stays_out_of_service(client, db, manager):
    room = make_room(db, code="A-103")
    client.post(f"/api/rooms/{room.id}/out-of-service", json={"reason": "Fuite d'eau"}, headers=manager)
    client.post(f"/api/rooms/{room.id}/archive", headers=manager)
    body = unarchive(client, manager, room.id).json()
    assert (body["status"], body["status_reason"]) == ("hors_service", "Fuite d'eau")


def test_room_that_is_not_archived_is_refused(client, db, manager):
    room = make_room(db, code="A-101")
    response = unarchive(client, manager, room.id)
    assert (response.status_code, response.json()["detail"]) == (409, "La salle A-101 n'est pas archivée.")


def test_unknown_room(client, manager):
    assert unarchive(client, manager, 999).status_code == 404


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_other_roles_get_403(client, db, make_user, role):
    room = make_room(db, status=RoomStatus.ARCHIVEE)
    assert unarchive(client, headers_for(client, make_user, role), room.id).status_code == 403
