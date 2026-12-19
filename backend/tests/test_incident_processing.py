"""Prendre en charge, commenter et clôturer un incident (SC-57 : EF-INCID-03)."""

import pytest
from sqlalchemy import select

from src.models.audit_log import AuditLog
from src.models.incident import Incident, IncidentCategory, IncidentStatus
from src.models.notification import Notification
from src.models.user import Role
from src.services import mail_service
from tests.factories import headers_for, make_room
from tests.helpers import reload_user

URL = "/api/incidents"


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def manager(client, db, make_user):
    headers = headers_for(client, make_user, Role.GESTIONNAIRE)
    user = reload_user(db, "gestionnaire@usms.ac.ma")
    user.full_name = "Gestionnaire Démo"
    db.commit()
    return headers


@pytest.fixture
def incident(db, teacher):
    incident = Incident(
        room=make_room(db, code="A-101"),
        reporter=reload_user(db, "enseignant@usms.ac.ma"),
        category=IncidentCategory.AUDIOVISUEL,
        description="Le vidéoprojecteur ne s'allume plus.",
    )
    db.add(incident)
    db.commit()
    return incident


def notifications(db):
    return [n.title for n in db.scalars(select(Notification).order_by(Notification.id))]


def test_take_an_open_incident(client, db, incident, manager):
    response = client.post(f"{URL}/{incident.id}/take", headers=manager)
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["assignee_name"]) == ("en_cours", "Gestionnaire Démo")
    assert body["taken_at"] and body["resolved_at"] is None
    [line] = db.scalars(select(AuditLog).where(AuditLog.action == "INCIDENT_TAKEN")).all()
    assert line.target == f"Incident n°{incident.id} : salle A-101, Audiovisuel"
    assert notifications(db) == [f"Incident n°{incident.id} pris en charge"]
    assert mail_service.OUTBOX[-1].to == "enseignant@usms.ac.ma"
    again = client.post(f"{URL}/{incident.id}/take", headers=manager)
    assert (again.status_code, again.json()["detail"]) == (
        409,
        "Seul un incident « Ouvert » se prend en charge : celui-ci est « En cours ».",
    )


def test_comments_are_visible_to_the_reporter(client, db, incident, manager, teacher):
    client.post(f"{URL}/{incident.id}/take", headers=manager)
    response = client.post(f"{URL}/{incident.id}/comments", json={"body": "  Lampe commandée.  "}, headers=manager)
    assert response.status_code == 201
    assert [c["body"] for c in response.json()["comments"]] == ["Lampe commandée."]
    [mine] = client.get(f"{URL}/me", headers=teacher).json()
    assert [(c["author_name"], c["body"]) for c in mine["comments"]] == [("Gestionnaire Démo", "Lampe commandée.")]
    assert notifications(db)[-1] == f"Incident n°{incident.id} : nouveau commentaire"
    assert "« Lampe commandée. »" in mail_service.OUTBOX[-1].body


def test_an_open_incident_can_be_commented(client, incident, manager):
    response = client.post(f"{URL}/{incident.id}/comments", json={"body": "Je passe voir demain."}, headers=manager)
    assert (response.status_code, response.json()["status"]) == (201, "ouvert")


def test_comment_must_say_something(client, incident, manager):
    assert client.post(f"{URL}/{incident.id}/comments", json={"body": "  "}, headers=manager).status_code == 422


def test_resolve_with_a_last_comment(client, db, incident, manager, teacher):
    client.post(f"{URL}/{incident.id}/take", headers=manager)
    response = client.post(f"{URL}/{incident.id}/resolve", json={"comment": "Lampe remplacée."}, headers=manager)
    body = response.json()
    assert (response.status_code, body["status"]) == (200, "resolu")
    assert body["resolved_at"] and [c["body"] for c in body["comments"]] == ["Lampe remplacée."]
    assert db.scalar(select(AuditLog).where(AuditLog.action == "INCIDENT_RESOLVED")) is not None
    assert notifications(db)[-1] == f"Incident n°{incident.id} résolu"
    assert "Commentaire : « Lampe remplacée. »" in mail_service.OUTBOX[-1].body
    assert client.get(f"{URL}/me", headers=teacher).json()[0]["status"] == "resolu"
    closed = client.post(f"{URL}/{incident.id}/comments", json={"body": "Encore un mot."}, headers=manager)
    assert (closed.status_code, closed.json()["detail"]) == (
        409,
        "L'incident est « Résolu » : il ne se commente plus.",
    )
    twice = client.post(f"{URL}/{incident.id}/resolve", json={}, headers=manager)
    assert (twice.status_code, twice.json()["detail"]) == (409, "L'incident est déjà « Résolu ».")


def test_resolve_without_comment(client, db, incident, manager):
    client.post(f"{URL}/{incident.id}/take", headers=manager)
    body = client.post(f"{URL}/{incident.id}/resolve", json={"comment": "   "}, headers=manager).json()
    assert (body["status"], body["comments"]) == ("resolu", [])
    assert "Commentaire" not in mail_service.OUTBOX[-1].body


def test_an_open_incident_is_taken_before_being_resolved(client, db, incident, manager):
    response = client.post(f"{URL}/{incident.id}/resolve", json={}, headers=manager)
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "Prenez d'abord l'incident en charge : il est encore « Ouvert ».",
    )
    db.refresh(incident)
    assert incident.status == IncidentStatus.OUVERT


def test_unknown_incident(client, manager):
    assert client.post(f"{URL}/999/take", headers=manager).json()["detail"] == "Incident introuvable."


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_only_the_manager_processes_incidents(client, make_user, incident, teacher, role):
    headers = teacher if role == Role.ENSEIGNANT else headers_for(client, make_user, role)
    for action, body in (("take", None), ("comments", {"body": "Un commentaire."}), ("resolve", {})):
        assert client.post(f"{URL}/{incident.id}/{action}", json=body, headers=headers).status_code == 403


def test_manager_list_shows_who_took_the_incident(client, incident, manager):
    client.post(f"{URL}/{incident.id}/take", headers=manager)
    [item] = client.get(URL, params={"status": "en_cours"}, headers=manager).json()
    assert (item["assignee_name"], item["status"]) == ("Gestionnaire Démo", "en_cours")
