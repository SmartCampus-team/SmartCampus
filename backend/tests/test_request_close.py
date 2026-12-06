"""Marquer une demande comme terminée (SC-43 : EF-REQ-12, ENF-18)."""

import pytest

from src.models.admin_request import RequestType
from src.models.user import Role
from src.services.request_service import create_request
from tests.factories import headers_for
from tests.helpers import reload_user


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def request_(db, make_user):
    make_user(email="omar@usms.ac.ma")
    return create_request(db, reload_user(db, "omar@usms.ac.ma"), RequestType.ATTESTATION_SCOLARITE, "Bourse")


def post(client, headers, request_id, action, body=None):
    return client.post(f"/api/requests/{request_id}/{action}", headers=headers, json=body)


def bring_to(client, headers, request_id, status):
    """Fait passer la demande par les étapes du tableau 13 jusqu'au statut voulu."""
    steps = {
        "en_attente": [],
        "en_cours": [("take", None)],
        "infos_demandees": [("take", None), ("ask-info", {"comment": "Pièce manquante"})],
        "acceptee": [("take", None), ("accept", {})],
        "refusee": [("take", None), ("refuse", {"comment": "Hors délai"})],
    }[status]
    for action, body in steps:
        assert post(client, headers, request_id, action, body).status_code == 200


def test_accepted_request_is_closed(client, registrar, request_):
    bring_to(client, registrar, request_.id, "acceptee")
    response = post(client, registrar, request_.id, "close")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "terminee"
    assert (body["history"][0]["from_status"], body["history"][0]["to_status"]) == ("acceptee", "terminee")


def test_finished_is_final(client, registrar, request_):
    bring_to(client, registrar, request_.id, "acceptee")
    post(client, registrar, request_.id, "close")
    assert post(client, registrar, request_.id, "close").json()["detail"] == "La demande est déjà « Terminée »."
    for action, body in [("take", None), ("accept", {}), ("refuse", {"comment": "x"}), ("ask-info", {"comment": "x"})]:
        assert post(client, registrar, request_.id, action, body).status_code == 409


@pytest.mark.parametrize("status", ["en_attente", "en_cours", "infos_demandees", "refusee"])
def test_unavailable_from_other_statuses(client, registrar, request_, status):
    bring_to(client, registrar, request_.id, status)
    response = post(client, registrar, request_.id, "close")
    assert response.status_code == 409
    assert response.json()["detail"].endswith("→ « Terminée ».")


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT])
def test_only_the_registrar_closes(client, make_user, registrar, request_, role):
    bring_to(client, registrar, request_.id, "acceptee")
    assert post(client, headers_for(client, make_user, role), request_.id, "close").status_code == 403
