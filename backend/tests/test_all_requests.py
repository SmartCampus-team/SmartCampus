"""Consulter et rechercher toutes les demandes (SC-37 : EF-REQ-08, ENF-03)."""

from datetime import timedelta

import pytest

from src.models.admin_request import RequestStatus, RequestType
from src.models.user import Role
from src.services import campus_clock, request_service
from tests.factories import headers_for

URL = "/api/requests"


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def students(make_user):
    return make_user(email="amine@usms.ac.ma"), make_user(email="salma@usms.ac.ma")


def deposit(db, user, days_ago, request_type=RequestType.ATTESTATION_SCOLARITE, status=RequestStatus.EN_ATTENTE):
    request = request_service.create_request(db, user, request_type, "Demande de test")
    request.status = status
    request.created_at = request.updated_at = campus_clock.now() - timedelta(days=days_ago)
    db.commit()
    return request


def numbers(response) -> list[str]:
    return [item["number"] for item in response.json()["items"]]


def test_registrar_sees_every_request_oldest_first(client, db, registrar, students):
    amine, salma = students
    recent = deposit(db, amine, 1)
    oldest = deposit(db, salma, 5)
    middle = deposit(db, amine, 3)
    response = client.get(URL, headers=registrar)
    assert response.status_code == 200
    assert numbers(response) == [oldest.number, middle.number, recent.number]
    first = response.json()["items"][0]
    assert first["student"] == {"id": salma.id, "full_name": "Étudiant Test", "email": "salma@usms.ac.ma"}
    assert (first["request_type"], first["status"]) == ("attestation_scolarite", "en_attente")
    assert first["created_at"] and first["updated_at"]


def test_search_by_number_or_student_email(client, db, registrar, students):
    amine, salma = students
    by_amine = deposit(db, amine, 2)
    by_salma = deposit(db, salma, 1)
    assert numbers(client.get(URL, params={"q": "SALMA@"}, headers=registrar)) == [by_salma.number]
    assert numbers(client.get(URL, params={"q": by_amine.number}, headers=registrar)) == [by_amine.number]


def test_filter_by_status_type_and_dates(client, db, registrar, students):
    amine, _ = students
    old = deposit(db, amine, 10, RequestType.RELEVE_NOTES)
    week = deposit(db, amine, 4, RequestType.RELEVE_NOTES, RequestStatus.ACCEPTEE)
    today = deposit(db, amine, 0, RequestType.DEMANDE_STAGE)
    assert numbers(client.get(URL, params={"status": "acceptee"}, headers=registrar)) == [week.number]
    assert numbers(client.get(URL, params={"type": "releve_notes"}, headers=registrar)) == [old.number, week.number]
    since = (campus_clock.today() - timedelta(days=5)).isoformat()
    assert numbers(client.get(URL, params={"date_from": since}, headers=registrar)) == [week.number, today.number]
    until = (campus_clock.today() - timedelta(days=4)).isoformat()
    assert numbers(client.get(URL, params={"date_to": until}, headers=registrar)) == [old.number, week.number]


def test_pending_screen_lists_only_pending_oldest_first(client, db, registrar, students):
    amine, salma = students
    deposit(db, amine, 9, status=RequestStatus.EN_COURS)
    second = deposit(db, salma, 2)
    first = deposit(db, amine, 6)
    response = client.get(URL, params={"status": "en_attente"}, headers=registrar)
    assert numbers(response) == [first.number, second.number]


def test_results_are_paginated(client, db, registrar, students):
    amine, _ = students
    deposited = [deposit(db, amine, days) for days in (5, 4, 3, 2, 1)]
    page = client.get(URL, params={"page": 2, "page_size": 2}, headers=registrar).json()
    assert [item["number"] for item in page["items"]] == [deposited[2].number, deposited[3].number]
    assert (page["total"], page["page"], page["page_size"]) == (5, 2, 2)
    assert client.get(URL, params={"page_size": 500}, headers=registrar).status_code == 422


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.GESTIONNAIRE, Role.ADMINISTRATEUR])
def test_only_the_registrar_lists_every_request(client, make_user, role):
    assert client.get(URL, headers=headers_for(client, make_user, role)).status_code == 403
