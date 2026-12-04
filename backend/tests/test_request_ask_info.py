"""Demander des informations complémentaires (SC-41 : EF-REQ-10, RG-15)."""

import pytest

from src.models.admin_request import AdminRequest, RequestType
from src.models.user import Role
from src.services.request_service import create_request
from src.services.request_workflow import INFO_COMMENT_REQUIRED
from tests.factories import headers_for
from tests.helpers import auth_header, login, reload_user

COMMENT = "Ajoutez une copie de votre carte d'étudiant, s'il vous plaît."


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def owner(client, make_user):
    make_user(email="salma@usms.ac.ma")
    return auth_header(login(client, "salma@usms.ac.ma").json()["access_token"])


@pytest.fixture
def request_(db, owner):
    return create_request(db, reload_user(db, "salma@usms.ac.ma"), RequestType.ATTESTATION_SCOLARITE, "Pour la CNSS")


@pytest.fixture
def in_progress(client, registrar, request_):
    client.post(f"/api/requests/{request_.id}/take", headers=registrar)
    return request_


def ask(client, headers, request_id, comment=COMMENT):
    return client.post(f"/api/requests/{request_id}/ask-info", headers=headers, json={"comment": comment})


def test_asking_for_information(client, registrar, in_progress):
    response = ask(client, registrar, in_progress.id, f"  {COMMENT}  ")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "infos_demandees"
    line = body["history"][0]
    assert (line["from_status"], line["to_status"], line["comment"]) == ("en_cours", "infos_demandees", COMMENT)
    assert line["author"]["role"] == "scolarite"


@pytest.mark.parametrize("comment", ["", "   "])
def test_comment_is_required(client, db, registrar, in_progress, comment):
    response = ask(client, registrar, in_progress.id, comment)
    assert (response.status_code, response.json()["detail"]) == (422, INFO_COMMENT_REQUIRED)
    db.expire_all()
    assert db.get(AdminRequest, in_progress.id).status.value == "en_cours"


def test_missing_body_is_rejected(client, registrar, in_progress):
    assert client.post(f"/api/requests/{in_progress.id}/ask-info", headers=registrar).status_code == 422


def test_student_sees_the_comment_on_the_detail(client, registrar, owner, in_progress):
    ask(client, registrar, in_progress.id)
    body = client.get(f"/api/requests/{in_progress.id}", headers=owner).json()
    assert body["status"] == "infos_demandees"
    assert body["history"][0]["comment"] == COMMENT


def test_only_from_in_progress(client, registrar, request_):
    response = ask(client, registrar, request_.id)  # encore « En attente »
    assert response.status_code == 409


def test_asking_twice(client, registrar, in_progress):
    ask(client, registrar, in_progress.id)
    response = ask(client, registrar, in_progress.id)
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "La demande est déjà « Informations complémentaires demandées ».",
    )


def test_not_after_a_decision(client, registrar, in_progress):
    client.post(f"/api/requests/{in_progress.id}/accept", headers=registrar, json={})
    assert ask(client, registrar, in_progress.id).status_code == 409


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT])
def test_only_the_registrar_asks(client, make_user, in_progress, role):
    assert ask(client, headers_for(client, make_user, role), in_progress.id).status_code == 403
