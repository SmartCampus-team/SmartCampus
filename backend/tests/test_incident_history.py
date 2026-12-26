from datetime import timedelta

import pytest

from src.models.incident import Incident, IncidentCategory, IncidentStatus
from src.models.user import Role
from src.services import campus_clock, incident_history_service
from tests.factories import headers_for, make_room

URL = "/api/incidents/search"
C, S = IncidentCategory, IncidentStatus


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def rooms(db, make_user):
    reporter = make_user(email="amine@usms.ac.ma", role=Role.ENSEIGNANT)
    a101, b201 = make_room(db, code="A-101"), make_room(db, code="B-201", building="Bâtiment B")
    for room, category, status, days_ago in (
        (a101, C.AUDIOVISUEL, S.RESOLU, 40),
        (b201, C.MOBILIER, S.OUVERT, 6),
        (b201, C.AUDIOVISUEL, S.RESOLU, 4),
        (b201, C.AUDIOVISUEL, S.EN_COURS, 2),
    ):
        db.add(
            Incident(
                room=room,
                reporter=reporter,
                category=category,
                description=f"{room.code} il y a {days_ago} jours",
                status=status,
                created_at=campus_clock.now() - timedelta(days=days_ago),
            )
        )
    db.commit()
    return {"A-101": a101.id, "B-201": b201.id}


def read(client, manager, **params):
    response = client.get(URL, params=params, headers=manager)
    assert response.status_code == 200
    return response.json()


def descriptions(body):
    return [item["description"] for item in body["items"]]


def test_newest_first_with_the_count_per_room(client, manager, rooms):
    body = read(client, manager)
    assert descriptions(body) == [
        "B-201 il y a 2 jours",
        "B-201 il y a 4 jours",
        "B-201 il y a 6 jours",
        "A-101 il y a 40 jours",
    ]
    assert [(room["code"], room["total"], room["unresolved"]) for room in body["rooms"]] == [
        ("B-201", 3, 2),
        ("A-101", 1, 0),
    ]


def test_filters_apply_to_the_list_and_to_the_counts(client, manager, rooms):
    body = read(client, manager, room_id=rooms["B-201"], category="audiovisuel")
    assert (body["total"], body["rooms"][0]["total"], len(body["rooms"])) == (2, 2, 1)
    assert descriptions(read(client, manager, status="ouvert")) == ["B-201 il y a 6 jours"]
    today = campus_clock.today()
    period = {
        "date_from": (today - timedelta(days=5)).isoformat(),
        "date_to": (today - timedelta(days=3)).isoformat(),
    }
    assert descriptions(read(client, manager, **period)) == ["B-201 il y a 4 jours"]


def test_pages_keep_the_total_and_the_counts(client, manager, rooms):
    body = read(client, manager, page=2, page_size=3)
    assert (body["total"], descriptions(body), len(body["rooms"])) == (4, ["A-101 il y a 40 jours"], 2)


def test_no_incident(client, manager):
    body = read(client, manager)
    assert (body["items"], body["total"], body["rooms"]) == ([], 0, [])


def test_inverted_period_is_refused(client, manager):
    response = client.get(URL, params={"date_from": "2026-12-10", "date_to": "2026-12-01"}, headers=manager)
    assert (response.status_code, response.json()["detail"]) == (422, incident_history_service.BAD_PERIOD)


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_other_roles_get_403(client, make_user, role):
    assert client.get(URL, headers=headers_for(client, make_user, role)).status_code == 403
