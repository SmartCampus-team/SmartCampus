from datetime import time

import pytest
from sqlalchemy import select

from src.models.audit_log import AuditLog
from src.models.booking import Booking, BookingStatus
from src.models.incident import Incident, IncidentCategory, IncidentStatus
from src.models.notification import Notification
from src.models.room import Room, RoomStatus
from src.models.user import Role
from src.services import incident_service
from tests.factories import headers_for, make_booking, make_room, open_day


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def reporter(make_user):
    return make_user(email="amine@usms.ac.ma", role=Role.ENSEIGNANT)


@pytest.fixture
def incident(db, reporter):
    incident = Incident(
        room=make_room(db, code="A-101"),
        reporter=reporter,
        category=IncidentCategory.ELECTRICITE,
        description="Plus de courant dans la salle.",
    )
    db.add(incident)
    db.commit()
    return incident


def close(client, headers, incident, reason="Panne électrique"):
    return client.post(f"/api/incidents/{incident.id}/out-of-service", json={"reason": reason}, headers=headers)


def test_same_effect_as_the_out_of_service_button(client, db, manager, make_user, incident):
    holder = make_user(email="salma@usms.ac.ma")
    booking = make_booking(db, incident.room, holder, open_day(2), time(10), time(12))
    body = close(client, manager, incident).json()
    assert (body["room_status"], body["status"]) == ("hors_service", "ouvert")

    db.expire_all()
    room = db.get(Room, incident.room_id)
    assert (room.status, room.status_reason) == (RoomStatus.HORS_SERVICE, "Panne électrique")
    cancelled = db.get(Booking, booking.id)
    assert (cancelled.status, cancelled.cancel_reason) == (
        BookingStatus.ANNULEE,
        "Salle hors service : Panne électrique",
    )
    kinds = {notice.user_id: notice.kind for notice in db.scalars(select(Notification))}
    assert kinds == {holder.id: "booking_cancelled_room", incident.reporter_id: "incident_update"}


def test_the_incident_keeps_the_trace(client, db, manager, incident):
    comments = close(client, manager, incident).json()["comments"]
    assert [comment["body"] for comment in comments] == [
        "Salle A-101 mise hors service : Panne électrique. 0 réservation annulée."
    ]
    actions = set(db.scalars(select(AuditLog.action)))
    assert {"ROOM_OUT_OF_SERVICE", "INCIDENT_ROOM_CLOSED"} <= actions


def test_already_out_of_service_changes_nothing(client, db, manager, incident):
    close(client, manager, incident)
    again = close(client, manager, incident)
    assert (again.status_code, again.json()["detail"]) == (409, "La salle A-101 est déjà hors service.")
    [listed] = client.get("/api/incidents", headers=manager).json()
    assert len(listed["comments"]) == 1


def test_resolved_incident_is_refused(client, db, manager, incident):
    incident.status = IncidentStatus.RESOLU
    db.commit()
    response = close(client, manager, incident)
    assert (response.status_code, response.json()["detail"]) == (409, incident_service.RESOLVED_ROOM)


def test_reason_is_required_and_unknown_incident(client, manager, incident):
    assert close(client, manager, incident, "  ").status_code == 422
    missing = client.post("/api/incidents/999/out-of-service", json={"reason": "Panne"}, headers=manager)
    assert missing.status_code == 404


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_other_roles_get_403(client, make_user, incident, role):
    assert close(client, headers_for(client, make_user, role), incident).status_code == 403
