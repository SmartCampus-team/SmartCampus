"""Afficher l'accueil de l'étudiant (SC-62 : EF-REQ-07)."""

from datetime import timedelta

import pytest

from src.models.admin_request import RequestStatus, RequestType
from src.models.user import Role
from src.services import campus_clock
from src.services.request_service import create_request
from tests.factories import headers_for
from tests.helpers import auth_header, login, reload_user

URL = "/api/requests/me/summary"


@pytest.fixture
def student(client, make_user):
    return headers_for(client, make_user, Role.ETUDIANT)


def deposit(db, email, status=RequestStatus.EN_ATTENTE, hours_ago=0):
    request = create_request(db, reload_user(db, email), RequestType.ATTESTATION_SCOLARITE, "Attestation")
    request.status = status
    request.updated_at = campus_clock.now() - timedelta(hours=hours_ago)
    db.commit()
    return request


def test_counts_by_status(client, db, student):
    email = "etudiant@usms.ac.ma"
    for status, hours in [
        (RequestStatus.EN_ATTENTE, 9),
        (RequestStatus.EN_ATTENTE, 8),
        (RequestStatus.ACCEPTEE, 7),
        (RequestStatus.REFUSEE, 6),
        (RequestStatus.INFOS_DEMANDEES, 5),
        (RequestStatus.TERMINEE, 4),
        (RequestStatus.EN_COURS, 3),
    ]:
        deposit(db, email, status, hours)
    body = client.get(URL, headers=student).json()
    assert body["counts"] == {
        "deposited": 7,
        "en_attente": 2,
        "en_cours": 1,
        "infos_demandees": 1,
        "acceptee": 1,
        "refusee": 1,
        "terminee": 1,
    }
    # Les 5 dernières, la dernière mise à jour d'abord
    assert [item["status"] for item in body["latest"]] == [
        "en_cours",
        "terminee",
        "infos_demandees",
        "refusee",
        "acceptee",
    ]
    assert body["latest"][0]["number"].startswith("DA-")


def test_only_my_requests(client, db, make_user, student):
    make_user(email="salma@usms.ac.ma")
    other = deposit(db, "salma@usms.ac.ma")
    mine = deposit(db, "etudiant@usms.ac.ma")
    body = client.get(URL, headers=student).json()
    assert body["counts"]["deposited"] == 1 and [item["id"] for item in body["latest"]] == [mine.id]
    salma = auth_header(login(client, "salma@usms.ac.ma").json()["access_token"])
    assert [item["id"] for item in client.get(URL, headers=salma).json()["latest"]] == [other.id]


def test_new_student_has_nothing_yet(client, student):
    body = client.get(URL, headers=student).json()
    assert body["counts"]["deposited"] == 0 and body["latest"] == []


@pytest.mark.parametrize("role", [Role.ENSEIGNANT, Role.SCOLARITE, Role.GESTIONNAIRE, Role.ADMINISTRATEUR])
def test_only_students_have_this_home(client, make_user, role):
    assert client.get(URL, headers=headers_for(client, make_user, role)).status_code == 403
