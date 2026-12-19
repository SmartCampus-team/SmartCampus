"""Suivre l'état de son signalement (SC-56 : EF-INCID-02)."""

from datetime import timedelta

import pytest

from src.models.incident import Incident, IncidentCategory, IncidentComment, IncidentStatus
from src.models.user import Role
from src.services import campus_clock
from tests.factories import headers_for, make_room
from tests.helpers import reload_user

URL = "/api/incidents/me"


def report(db, room, reporter, description, category=IncidentCategory.AUDIOVISUEL, hours_ago=0, **extra):
    moment = campus_clock.now() - timedelta(hours=hours_ago)
    incident = Incident(
        room=room,
        reporter=reporter,
        category=category,
        description=description,
        created_at=moment,
        updated_at=moment,
        **extra,
    )
    db.add(incident)
    db.commit()
    return incident


@pytest.fixture
def room(db):
    return make_room(db, code="A-101", building="Bâtiment A")


def test_lists_my_incidents_with_room_category_date_and_status(client, db, make_user, room):
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    me = reload_user(db, "enseignant@usms.ac.ma")
    older = report(db, room, me, "Le vidéoprojecteur ne s'allume plus.", hours_ago=30)
    newer = report(db, room, me, "La prise près du bureau ne marche pas.", IncidentCategory.ELECTRICITE, 2)
    newer.status = IncidentStatus.EN_COURS
    db.commit()
    body = client.get(URL, headers=teacher).json()
    assert [item["id"] for item in body] == [newer.id, older.id]
    first = body[0]
    assert (first["room_code"], first["room_building"], first["category"], first["status"]) == (
        "A-101",
        "Bâtiment A",
        "electricite",
        "en_cours",
    )
    assert first["created_at"] and first["comments"] == []


def test_comments_of_the_manager_are_listed_oldest_first(client, db, make_user, room):
    student = headers_for(client, make_user, Role.ETUDIANT)
    headers_for(client, make_user, Role.GESTIONNAIRE)
    manager = reload_user(db, "gestionnaire@usms.ac.ma")
    manager.full_name = "Gestionnaire Démo"
    db.commit()
    incident = report(db, room, reload_user(db, "etudiant@usms.ac.ma"), "Trois chaises cassées au fond.")
    now = campus_clock.now()
    incident.comments = [
        IncidentComment(author=manager, body="Le menuisier passe jeudi.", created_at=now - timedelta(hours=1)),
        IncidentComment(author=manager, body="Chaises remplacées.", created_at=now),
    ]
    db.commit()
    [item] = client.get(URL, headers=student).json()
    assert [(c["author_name"], c["body"]) for c in item["comments"]] == [
        ("Gestionnaire Démo", "Le menuisier passe jeudi."),
        ("Gestionnaire Démo", "Chaises remplacées."),
    ]


def test_i_only_see_my_own_incidents(client, db, make_user, room):
    student = headers_for(client, make_user, Role.ETUDIANT)
    teacher = headers_for(client, make_user, Role.ENSEIGNANT)
    mine = report(db, room, reload_user(db, "etudiant@usms.ac.ma"), "Le Wi-Fi ne passe pas dans la salle.")
    report(db, room, reload_user(db, "enseignant@usms.ac.ma"), "Le vidéoprojecteur ne s'allume plus.")
    assert [item["id"] for item in client.get(URL, headers=student).json()] == [mine.id]
    assert len(client.get(URL, headers=teacher).json()) == 1


def test_nothing_reported_yet(client, make_user):
    assert client.get(URL, headers=headers_for(client, make_user, Role.ETUDIANT)).json() == []


@pytest.mark.parametrize("role", [Role.GESTIONNAIRE, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_only_reporters_have_my_incidents(client, make_user, role):
    assert client.get(URL, headers=headers_for(client, make_user, role)).status_code == 403


def test_manager_list_shows_the_comments_too(client, db, make_user, room):
    manager_headers = headers_for(client, make_user, Role.GESTIONNAIRE)
    manager = reload_user(db, "gestionnaire@usms.ac.ma")
    incident = report(db, room, manager, "Néon qui clignote.", IncidentCategory.ELECTRICITE)
    incident.comments = [IncidentComment(author=manager, body="Néon commandé.")]
    db.commit()
    [item] = client.get("/api/incidents", headers=manager_headers).json()
    assert [comment["body"] for comment in item["comments"]] == ["Néon commandé."]
