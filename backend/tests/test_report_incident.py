"""Signaler un incident sur une salle (SC-55 : EF-INCID-01)."""

import pytest
from sqlalchemy import select

from src.models.audit_log import AuditLog
from src.models.incident import Incident, IncidentStatus
from src.models.room import RoomStatus
from src.models.user import Role
from src.services import attachment_service
from tests.factories import headers_for, make_room

URL = "/api/incidents"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PDF = b"%PDF-1.7\n" + b"\x00" * 64


@pytest.fixture
def room(db):
    return make_room(db, code="A-101")


def form(room, **extra):
    return {
        "room_id": str(room.id),
        "category": "audiovisuel",
        "description": "Le vidéoprojecteur ne s'allume plus.",
        **extra,
    }


@pytest.mark.parametrize("role", [Role.ENSEIGNANT, Role.ETUDIANT])
def test_report_creates_an_open_incident(client, db, make_user, room, role):
    headers = headers_for(client, make_user, role)
    response = client.post(URL, data=form(room), headers=headers)
    assert response.status_code == 201
    body = response.json()
    assert (body["room_code"], body["category"], body["status"], body["has_photo"]) == (
        "A-101",
        "audiovisuel",
        "ouvert",
        False,
    )
    assert body["description"] == "Le vidéoprojecteur ne s'allume plus."
    incident = db.get(Incident, body["id"])
    assert incident.status == IncidentStatus.OUVERT and incident.reporter.email == f"{role.value}@usms.ac.ma"
    [line] = db.scalars(select(AuditLog).where(AuditLog.action == "INCIDENT_REPORTED")).all()
    assert line.target == f"Incident n°{incident.id} : salle A-101, Audiovisuel"
    assert line.actor_email == f"{role.value}@usms.ac.ma"


@pytest.mark.parametrize(
    ("name", "content", "media_type"), [("panne.png", PNG, "image/png"), ("panne.JPG", JPG, "image/jpeg")],
ids=["png", "jpg"],
)
def test_photo_is_optional_and_served_to_the_reporter_and_the_manager(
    client, make_user, room, name, content, media_type
):
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    response = client.post(URL, data=form(room), files={"photo": (name, content, "image/png")}, headers=teacher)
    assert response.status_code == 201 and response.json()["has_photo"] is True
    photo_url = f"{URL}/{response.json()['id']}/photo"
    served = client.get(photo_url, headers=teacher)
    assert (served.status_code, served.content, served.headers["content-type"]) == (200, content, media_type)
    assert served.headers["x-content-type-options"] == "nosniff"
    manager = headers_for(client, make_user, Role.GESTIONNAIRE)
    assert client.get(photo_url, headers=manager).status_code == 200
    student = headers_for(client, make_user, Role.ETUDIANT)
    assert client.get(photo_url, headers=student).json()["detail"] == "Incident introuvable."


@pytest.mark.parametrize(
    ("content", "status", "detail"),
    [
        (PDF, 415, "« panne.png » n'est pas une photo JPG ou PNG : seuls ces formats sont acceptés."),
        (b"", 422, "« panne.png » est vide."),
        (
            PNG + b"\x00" * attachment_service.MAX_BYTES,
            413,
            "« panne.png » dépasse 5 Mo : choisissez un fichier plus léger.",
        ),
    ],
    ids=["pdf-renomme", "fichier-vide", "trop-gros"],

)
def test_photo_is_checked_like_a_request_attachment(client, db, make_user, room, content, status, detail):
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    photo = {"photo": ("panne.png", content, "image/png")}
    response = client.post(URL, data=form(room), files=photo, headers=teacher)
    assert (response.status_code, response.json()["detail"]) == (status, detail)
    assert db.scalars(select(Incident)).all() == []


def test_photo_route_without_photo_or_unknown(client, make_user, room):
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    incident = client.post(URL, data=form(room), headers=teacher).json()
    response = client.get(f"{URL}/{incident['id']}/photo", headers=teacher)
    assert (response.status_code, response.json()["detail"]) == (404, "Cet incident n'a pas de photo.")
    assert client.get(f"{URL}/999/photo", headers=teacher).status_code == 404


def test_description_and_category_are_required(client, make_user, room):
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    assert client.post(URL, data=form(room, description="  panne  "), headers=teacher).status_code == 422
    assert client.post(URL, data=form(room, category="fuite"), headers=teacher).status_code == 422
    assert client.post(URL, data={"room_id": str(room.id)}, headers=teacher).status_code == 422


def test_archived_or_unknown_room(client, db, make_user):
    archived = make_room(db, code="Z-001", status=RoomStatus.ARCHIVEE)
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    assert client.post(URL, data=form(archived), headers=teacher).json()["detail"] == "Salle introuvable."
    out_of_service = make_room(db, code="Z-002", status=RoomStatus.HORS_SERVICE)
    assert client.post(URL, data=form(out_of_service), headers=teacher).status_code == 201


def test_manager_sees_every_incident_newest_first(client, db, make_user, room):
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    student = headers_for(client, make_user, Role.ETUDIANT)
    first = client.post(URL, data=form(room), headers=teacher).json()
    chairs = form(room, category="mobilier", description="Trois chaises cassées.")
    second = client.post(URL, data=chairs, headers=student).json()
    manager = headers_for(client, make_user, Role.GESTIONNAIRE)
    listed = client.get(URL, headers=manager).json()
    assert [item["id"] for item in listed] == [second["id"], first["id"]]
    assert listed[0]["reporter_name"] == "Étudiant Test"
    db.get(Incident, first["id"]).status = IncidentStatus.RESOLU
    db.commit()
    open_only = client.get(URL, params={"status": "ouvert"}, headers=manager).json()
    assert [item["id"] for item in open_only] == [second["id"]]


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_only_the_manager_sees_the_list(client, make_user, role):
    headers = headers_for(client, make_user, role)
    assert client.get(URL, headers=headers).status_code == 403


@pytest.mark.parametrize("role", [Role.GESTIONNAIRE, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_only_students_and_teachers_report(client, make_user, room, role):
    headers = headers_for(client, make_user, role)
    assert client.post(URL, data=form(room), headers=headers).status_code == 403
