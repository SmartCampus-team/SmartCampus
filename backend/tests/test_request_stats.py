from datetime import timedelta

import pytest

from src.models.admin_request import RequestStatus, RequestType
from src.models.user import Role
from src.services import campus_clock
from src.services.request_service import create_request
from tests.factories import headers_for
from tests.helpers import reload_user

URL = "/api/stats/requests"


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def students(db, make_user):
    make_user(email="amine@usms.ac.ma")
    make_user(email="salma@usms.ac.ma")


def deposit(db, email, request_type, status=RequestStatus.EN_ATTENTE, days_ago=0, decided_after=None):
    """Une demande déposée il y a `days_ago` jours, décidée `decided_after` jours plus tard."""
    request = create_request(db, reload_user(db, email), request_type, "Demande de test")
    request.created_at = campus_clock.now() - timedelta(days=days_ago)
    request.status = status
    if decided_after is not None:
        request.decided_at = request.created_at + timedelta(days=decided_after)
    db.commit()
    return request


@pytest.fixture
def requests(db, students):
    return [
        deposit(db, "amine@usms.ac.ma", RequestType.ATTESTATION_SCOLARITE, RequestStatus.ACCEPTEE, 10, 2),
        deposit(db, "amine@usms.ac.ma", RequestType.RELEVE_NOTES, RequestStatus.REFUSEE, 8, 4),
        deposit(db, "salma@usms.ac.ma", RequestType.ATTESTATION_SCOLARITE, RequestStatus.TERMINEE, 6, 1.5),
        deposit(db, "salma@usms.ac.ma", RequestType.DEMANDE_STAGE, RequestStatus.EN_COURS, 3),
        deposit(db, "amine@usms.ac.ma", RequestType.ATTESTATION_SCOLARITE, RequestStatus.EN_ATTENTE, 0),
    ]


def test_counts_by_status_and_type_recent_and_average_delay(client, registrar, requests):
    body = client.get(URL, headers=registrar).json()
    assert body["total"] == 5
    assert [(item["status"], item["count"]) for item in body["by_status"]] == [
        ("en_attente", 1),
        ("en_cours", 1),
        ("infos_demandees", 0),
        ("acceptee", 1),
        ("refusee", 1),
        ("terminee", 1),
    ]
    assert body["by_type"][:3] == [
        {"request_type": "attestation_scolarite", "count": 3},
        {"request_type": "demande_stage", "count": 1},
        {"request_type": "releve_notes", "count": 1},
    ]
    assert body["decided"] == 3 and body["average_processing_days"] == 2.5  # (2 + 4 + 1,5) / 3
    assert [item["id"] for item in body["recent"]] == [r.id for r in reversed(requests)]
    assert body["recent"][0]["student"]["email"] == "amine@usms.ac.ma"


def test_filters_apply_to_every_indicator(client, registrar, requests):
    today = campus_clock.today()
    params = {"email": "AMINE", "date_from": (today - timedelta(days=9)).isoformat(), "date_to": today.isoformat()}
    body = client.get(URL, params=params, headers=registrar).json()
    assert body["total"] == 2  # relevé refusé et attestation en attente
    assert {item["status"]: item["count"] for item in body["by_status"]}["refusee"] == 1
    assert (body["decided"], body["average_processing_days"]) == (1, 4.0)
    assert [item["id"] for item in body["recent"]] == [requests[4].id, requests[1].id]

    accepted = {"type": "attestation_scolarite", "status": "acceptee"}
    by_type = client.get(URL, params=accepted, headers=registrar).json()
    assert (by_type["total"], by_type["average_processing_days"]) == (1, 2.0)


def test_no_decision_yet(client, registrar, students, db):
    deposit(db, "amine@usms.ac.ma", RequestType.AUTRE)
    body = client.get(URL, headers=registrar).json()
    assert (body["total"], body["decided"], body["average_processing_days"]) == (1, 0, None)


def test_recent_list_is_limited(client, registrar, students, db):
    for _ in range(10):
        deposit(db, "salma@usms.ac.ma", RequestType.RECLAMATION)
    body = client.get(URL, headers=registrar).json()
    assert (body["total"], len(body["recent"])) == (10, 8)


def test_bad_filter(client, registrar):
    assert client.get(URL, params={"status": "perdue"}, headers=registrar).status_code == 422


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.GESTIONNAIRE, Role.ADMINISTRATEUR])
def test_only_the_registrar_sees_the_dashboard(client, make_user, role):
    assert client.get(URL, headers=headers_for(client, make_user, role)).status_code == 403
