"""Historiser chaque changement de statut (SC-39 : EF-REQ-13, RG-13)."""

import pytest
from sqlalchemy import func, select

from src.main import app
from src.models.admin_request import RequestStatus, RequestType
from src.models.request_history import RequestHistory
from src.models.user import Role
from src.services import request_workflow
from src.services.common import ServiceError
from src.services.request_service import create_request
from tests.factories import headers_for
from tests.helpers import reload_user


@pytest.fixture
def student(client, make_user):
    return headers_for(client, make_user, Role.ETUDIANT)


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def request_(db, student):
    me = reload_user(db, "etudiant@usms.ac.ma")
    return create_request(db, me, RequestType.RELEVE_NOTES, "Relevé du semestre 3")


def history(client, headers, request_id) -> list[dict]:
    return client.get(f"/api/requests/{request_id}", headers=headers).json()["history"]


def test_deposit_creates_the_first_line(client, student, request_):
    [line] = history(client, student, request_.id)
    assert (line["from_status"], line["to_status"], line["comment"]) == (None, "en_attente", None)
    assert line["author"] == {"full_name": "Étudiant Test", "role": "etudiant"}
    assert line["created_at"]


def test_each_transition_adds_a_line_newest_first(client, student, registrar, request_):
    client.post(f"/api/requests/{request_.id}/take", headers=registrar)
    lines = history(client, student, request_.id)
    assert [(line["from_status"], line["to_status"]) for line in lines] == [
        ("en_attente", "en_cours"),
        (None, "en_attente"),
    ]
    assert lines[0]["author"] == {"full_name": "Étudiant Test", "role": "scolarite"}
    assert lines[0]["created_at"] >= lines[1]["created_at"]


def test_comment_and_author_are_recorded(db, make_user, request_):
    agent = make_user(email="agent@usms.ac.ma", role=Role.SCOLARITE)
    request_workflow.transition(db, request_, RequestStatus.EN_COURS, agent)
    request_workflow.transition(db, request_, RequestStatus.INFOS_DEMANDEES, agent, "Ajoutez votre carte d'étudiant")
    db.commit()
    line = db.scalar(select(RequestHistory).where(RequestHistory.to_status == RequestStatus.INFOS_DEMANDEES))
    assert (line.from_status, line.comment, line.author_id) == (
        RequestStatus.EN_COURS,
        "Ajoutez votre carte d'étudiant",
        agent.id,
    )
    assert line.created_at == request_.updated_at


def test_refused_transition_writes_no_line(db, make_user, request_):
    agent = make_user(email="agent@usms.ac.ma", role=Role.SCOLARITE)
    with pytest.raises(ServiceError):
        request_workflow.transition(db, request_, RequestStatus.ACCEPTEE, agent)
    db.commit()
    assert db.scalar(select(func.count()).select_from(RequestHistory)) == 1  # la ligne du dépôt seulement


def test_registrar_sees_the_history_too(client, registrar, request_):
    assert len(history(client, registrar, request_.id)) == 1


def test_no_route_modifies_or_deletes_history():
    """Aucune route ne modifie ni ne supprime l'historique : on le lit seulement avec le détail."""
    paths = app.openapi()["paths"]
    assert not [path for path in paths if "history" in path]
    assert set(paths["/api/requests/{request_id}"]) == {"get"}
    for path, operations in paths.items():
        if path.startswith("/api/requests"):
            assert not {"put", "patch", "delete"} & set(operations), path


def test_take_returns_the_updated_history(client, registrar, request_):
    body = client.post(f"/api/requests/{request_.id}/take", headers=registrar).json()
    assert [line["to_status"] for line in body["history"]] == ["en_cours", "en_attente"]
