"""Consulter l'historique des actions sensibles (SC-60 : EF-ADMIN-02, ENF-14)."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from src.main import app
from src.models.admin_request import RequestType
from src.models.audit_log import AuditLog
from src.models.user import Role
from src.services import audit_service, campus_clock
from src.services.request_service import create_request
from tests.factories import booking_body, headers_for, make_room, open_day
from tests.helpers import login, reload_user

URL = "/api/audit"


@pytest.fixture
def admin(client, make_user):
    return headers_for(client, make_user, Role.ADMINISTRATEUR)


def db_now(db):
    """Heure de PostgreSQL : c'est elle qui date les lignes d'AuditLog (server_default now())."""
    return db.scalar(select(func.now()))


def add_line(db, action, email, target=None, days_ago=0):
    line = AuditLog(
        action=action,
        actor_email=email,
        target=target,
        created_at=db_now(db) - timedelta(days=days_ago),
    )
    db.add(line)
    db.commit()
    return line


def test_lines_newest_first_with_actor_action_target_and_date(client, db, admin):
    old = add_line(db, "ROOM_CREATED", "gestionnaire@usms.ac.ma", "A-101", days_ago=3)
    body = client.get(URL, headers=admin).json()
    assert body["total"] == 2 and (body["page"], body["page_size"]) == (1, 50)
    newest, oldest = body["items"]
    assert (newest["action"], newest["action_label"], newest["actor_email"]) == (
        "LOGIN_SUCCESS",
        "Connexion",
        "administrateur@usms.ac.ma",
    )
    assert newest["actor_name"] == "Étudiant Test"  # nom du compte de l'acteur
    assert (oldest["id"], oldest["target"], oldest["actor_name"]) == (old.id, "A-101", None)
    assert oldest["created_at"] < newest["created_at"]


def test_filter_by_actor_action_and_period(client, db, admin):
    add_line(db, "BOOKING_CREATED", "amine@usms.ac.ma", "réservation 1", days_ago=10)
    add_line(db, "BOOKING_CANCELLED", "amine@usms.ac.ma", "réservation 1", days_ago=2)
    add_line(db, "BOOKING_CREATED", "salma@usms.ac.ma", "réservation 2", days_ago=2)

    def search(**params):
        items = client.get(URL, params=params, headers=admin).json()["items"]
        return [(item["action"], item["actor_email"]) for item in items]

    assert search(actor="AMINE") == [("BOOKING_CANCELLED", "amine@usms.ac.ma"), ("BOOKING_CREATED", "amine@usms.ac.ma")]
    assert search(actor="Test") == [("LOGIN_SUCCESS", "administrateur@usms.ac.ma")]  # par le nom du compte
    assert search(action="BOOKING_CREATED") == [
        ("BOOKING_CREATED", "salma@usms.ac.ma"),
        ("BOOKING_CREATED", "amine@usms.ac.ma"),
    ]
    today = db_now(db).astimezone(campus_clock.campus_tz()).date()
    period = {"date_from": (today - timedelta(days=3)).isoformat(), "date_to": (today - timedelta(days=1)).isoformat()}
    assert search(**period) == [("BOOKING_CREATED", "salma@usms.ac.ma"), ("BOOKING_CANCELLED", "amine@usms.ac.ma")]
    assert search(**period, actor="salma", action="BOOKING_CREATED") == [("BOOKING_CREATED", "salma@usms.ac.ma")]


def test_inverted_period_is_refused(client, admin):
    params = {"date_from": "2026-12-10", "date_to": "2026-12-01"}
    response = client.get(URL, params=params, headers=admin)
    assert (response.status_code, response.json()["detail"]) == (422, audit_service.BAD_PERIOD)


def test_pagination(client, db, admin):
    for number in range(5):
        add_line(db, "ROOM_UPDATED", "gestionnaire@usms.ac.ma", f"salle {number}", days_ago=1)
    first = client.get(URL, params={"page_size": 4}, headers=admin).json()
    second = client.get(URL, params={"page_size": 4, "page": 2}, headers=admin).json()
    assert (first["total"], len(first["items"]), len(second["items"])) == (6, 4, 2)
    assert not {item["id"] for item in first["items"]} & {item["id"] for item in second["items"]}


def test_actions_of_the_filter_have_a_label(client, db, admin):
    add_line(db, "CUSTOM_ACTION", "admin@usms.ac.ma")
    actions = {item["action"]: item["label"] for item in client.get(f"{URL}/actions", headers=admin).json()}
    assert actions["INCIDENT_REPORTED"] == "Incident signalé"
    assert actions["CUSTOM_ACTION"] == "CUSTOM_ACTION"  # écrite en base, sans libellé : son nom technique


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.GESTIONNAIRE, Role.SCOLARITE])
def test_other_roles_get_403(client, make_user, role):
    headers = headers_for(client, make_user, role)
    assert client.get(URL, headers=headers).status_code == 403
    assert client.get(f"{URL}/actions", headers=headers).status_code == 403


def test_no_route_modifies_or_deletes_a_line():
    paths = app.openapi()["paths"]
    audit_paths = {path: sorted(methods) for path, methods in paths.items() if "audit" in path}
    assert audit_paths == {"/api/audit": ["get"], "/api/audit/actions": ["get"]}


def test_no_service_deletes_or_updates_a_line():
    """Le journal n'est écrit que par audit_service.record : aucun code ne le modifie ni ne le supprime."""
    import pathlib
    import re

    sources = pathlib.Path(__file__).resolve().parents[1].joinpath("src").rglob("*.py")
    pattern = re.compile(r"(delete|update)\(\s*AuditLog\b")
    assert [str(path) for path in sources if pattern.search(path.read_text(encoding="utf-8"))] == []


def test_each_sensitive_action_writes_its_line(client, db, make_user, admin):
    """Connexions et échecs, réservations, annulations, signalements et décisions sur les demandes."""
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    login(client, "enseignant@usms.ac.ma", "mauvais-mot-de-passe")
    room = make_room(db)
    booking = client.post("/api/bookings", json=booking_body(room, open_day(2), "10:00", "11:00"), headers=teacher)
    client.post(f"/api/bookings/{booking.json()['id']}/cancel", json={}, headers=teacher)
    incident = {"room_id": str(room.id), "category": "audiovisuel", "description": "Vidéoprojecteur en panne."}
    client.post("/api/incidents", data=incident, headers=teacher)
    registrar = headers_for(client, make_user, Role.SCOLARITE)
    make_user(email="amine@usms.ac.ma")
    request = create_request(db, reload_user(db, "amine@usms.ac.ma"), RequestType.ATTESTATION_SCOLARITE, "Attestation")
    client.post(f"/api/requests/{request.id}/take", headers=registrar)
    client.post(f"/api/requests/{request.id}/accept", json={"comment": "Prête au guichet."}, headers=registrar)

    actions = {item["action"] for item in client.get(URL, params={"page_size": 100}, headers=admin).json()["items"]}
    assert {
        "LOGIN_SUCCESS",
        "LOGIN_FAILED",
        "BOOKING_CREATED",
        "BOOKING_CANCELLED",
        "INCIDENT_REPORTED",
        "REQUEST_ACCEPTED",
    } <= actions
    assert all(audit_service.label(action) != action for action in actions)  # chacune a son libellé
