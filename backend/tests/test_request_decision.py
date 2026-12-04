"""Accepter ou refuser une demande (SC-40 : EF-REQ-11, RG-15, ENF-18)."""

import pytest
from sqlalchemy import select

from src.models.admin_request import AdminRequest, RequestType
from src.models.audit_log import AuditLog
from src.models.user import Role
from src.services.request_service import create_request
from src.services.request_workflow import REFUSAL_REASON_REQUIRED
from tests.factories import headers_for
from tests.helpers import auth_header, login, reload_user

MOTIF = "Le stage doit être validé d'abord par le responsable de filière."


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def owner(client, make_user):
    make_user(email="amine@usms.ac.ma")
    return auth_header(login(client, "amine@usms.ac.ma").json()["access_token"])


@pytest.fixture
def request_(db, owner):
    student = reload_user(db, "amine@usms.ac.ma")
    return create_request(db, student, RequestType.DEMANDE_STAGE, "Convention de stage")


@pytest.fixture
def in_progress(client, registrar, request_):
    assert client.post(f"/api/requests/{request_.id}/take", headers=registrar).status_code == 200
    return request_


def decide(client, headers, request_id, action, comment=None):
    body = None if comment is None else {"comment": comment}
    return client.post(f"/api/requests/{request_id}/{action}", headers=headers, json=body)


def audit(db, action):
    return db.scalars(select(AuditLog).where(AuditLog.action == action)).all()


def test_accept_moves_to_accepted_and_records_the_decision(client, db, registrar, in_progress):
    response = decide(client, registrar, in_progress.id, "accept", "  Votre convention est prête au guichet.  ")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "acceptee"
    assert body["response"] == "Votre convention est prête au guichet."
    assert body["decided_by"]["email"] == "scolarite@usms.ac.ma"
    assert body["decided_at"] == body["updated_at"]
    assert body["history"][0]["to_status"] == "acceptee"

    db.expire_all()
    stored = db.get(AdminRequest, in_progress.id)
    assert stored.decided_by_id == reload_user(db, "scolarite@usms.ac.ma").id
    assert stored.decided_at is not None
    [entry] = audit(db, "REQUEST_ACCEPTED")
    assert (entry.actor_email, entry.target) == ("scolarite@usms.ac.ma", stored.number)
    assert entry.ip_address


def test_accept_without_message(client, registrar, in_progress):
    body = decide(client, registrar, in_progress.id, "accept").json()
    assert (body["status"], body["response"]) == ("acceptee", None)
    assert decide(client, registrar, in_progress.id, "accept").status_code == 409  # déjà acceptée


@pytest.mark.parametrize("comment", [None, "", "    "])
def test_refusal_without_reason_is_blocked(client, db, registrar, in_progress, comment):
    response = decide(client, registrar, in_progress.id, "refuse", comment)
    assert response.status_code == 422
    if comment is not None:
        assert response.json()["detail"] == REFUSAL_REASON_REQUIRED
    db.expire_all()
    assert db.get(AdminRequest, in_progress.id).status.value == "en_cours"
    assert audit(db, "REQUEST_REFUSED") == []


def test_refusal_with_reason(client, db, registrar, in_progress):
    body = decide(client, registrar, in_progress.id, "refuse", MOTIF).json()
    assert (body["status"], body["response"]) == ("refusee", MOTIF)
    assert body["history"][0]["comment"] == MOTIF
    assert body["decided_by"]["email"] == "scolarite@usms.ac.ma"
    [entry] = audit(db, "REQUEST_REFUSED")
    assert entry.target == body["number"]


def test_refused_is_final(client, registrar, in_progress):
    decide(client, registrar, in_progress.id, "refuse", MOTIF)
    response = decide(client, registrar, in_progress.id, "accept")
    assert response.status_code == 409
    assert response.json()["detail"] == "Transition impossible : « Refusée » → « Acceptée »."


@pytest.mark.parametrize("action", ["accept", "refuse"])
def test_pending_request_cannot_be_decided(client, registrar, request_, action):
    response = decide(client, registrar, request_.id, action, MOTIF)
    assert response.status_code == 409
    assert response.json()["detail"].startswith("Transition impossible : « En attente »")


def test_reason_is_limited_to_1000_characters(client, registrar, in_progress):
    assert decide(client, registrar, in_progress.id, "refuse", "x" * 1001).status_code == 422


def test_student_sees_the_reason_on_the_detail(client, registrar, owner, in_progress):
    decide(client, registrar, in_progress.id, "refuse", MOTIF)
    body = client.get(f"/api/requests/{in_progress.id}", headers=owner).json()
    assert (body["status"], body["response"]) == ("refusee", MOTIF)
    assert body["decided_at"]


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.GESTIONNAIRE])
@pytest.mark.parametrize("action", ["accept", "refuse"])
def test_only_the_registrar_decides(client, make_user, in_progress, role, action):
    headers = headers_for(client, make_user, role)
    assert decide(client, headers, in_progress.id, action, MOTIF).status_code == 403


def test_owner_cannot_decide_either(client, owner, in_progress):
    assert decide(client, owner, in_progress.id, "accept").status_code == 403


def test_unknown_request(client, registrar):
    assert decide(client, registrar, 9999, "refuse", MOTIF).status_code == 404
