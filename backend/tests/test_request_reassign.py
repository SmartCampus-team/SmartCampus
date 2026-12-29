import pytest
from sqlalchemy import select

from src.models.admin_request import RequestStatus, RequestType
from src.models.audit_log import AuditLog
from src.models.notification import Notification
from src.models.user import Role
from src.services import request_workflow
from src.services.request_service import create_request
from tests.factories import headers_for
from tests.helpers import reload_user


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def colleague(db, make_user):
    user = make_user(email="nadia@usms.ac.ma", role=Role.SCOLARITE)
    user.full_name = "Nadia Alami"
    db.commit()
    return user


@pytest.fixture
def request_id(client, db, make_user, registrar):
    make_user()
    request = create_request(db, reload_user(db), RequestType.ATTESTATION_SCOLARITE, "Attestation")
    assert client.post(f"/api/requests/{request.id}/take", headers=registrar).status_code == 200
    return request.id


def reassign(client, headers, request_id, agent_id, comment=""):
    body = {"agent_id": agent_id, "comment": comment}
    return client.post(f"/api/requests/{request_id}/reassign", json=body, headers=headers)


def test_agent_changes_and_status_does_not(client, registrar, colleague, request_id):
    body = reassign(client, registrar, request_id, colleague.id, "Reste la signature.").json()
    assert (body["agent"]["full_name"], body["status"]) == ("Nadia Alami", "en_cours")
    line = body["history"][0]
    assert (line["from_status"], line["to_status"]) == ("en_cours", "en_cours")
    assert line["comment"] == "Agent responsable : Étudiant Test → Nadia Alami\nReste la signature."


def test_new_agent_is_told_and_the_change_is_audited(client, db, registrar, colleague, request_id):
    reassign(client, registrar, request_id, colleague.id, "Reste la signature.")
    [notice] = db.scalars(select(Notification).where(Notification.user_id == colleague.id)).all()
    assert (notice.kind, notice.link) == ("request_reassigned", f"/demandes/{request_id}")
    assert "Reste la signature." in notice.body
    target = db.scalar(select(AuditLog.target).where(AuditLog.action == "REQUEST_REASSIGNED"))
    assert target.endswith("Agent responsable : Étudiant Test → Nadia Alami")


def test_an_agent_can_take_over_a_request_without_being_notified(client, db, registrar, colleague, request_id):
    reassign(client, registrar, request_id, colleague.id)
    me = reload_user(db, "scolarite@usms.ac.ma")
    assert reassign(client, registrar, request_id, me.id).json()["agent"]["email"] == me.email
    assert db.scalars(select(Notification).where(Notification.user_id == me.id)).all() == []


def test_refusals(client, db, registrar, colleague, request_id, make_user):
    me = reload_user(db, "scolarite@usms.ac.ma")
    same = reassign(client, registrar, request_id, me.id)
    assert (same.status_code, same.json()["detail"]) == (409, request_workflow.SAME_AGENT.format(name=me.full_name))
    inactive = make_user(email="ancien@usms.ac.ma", role=Role.SCOLARITE, is_active=False)
    for agent_id in (inactive.id, reload_user(db).id, 999999):
        response = reassign(client, registrar, request_id, agent_id)
        assert (response.status_code, response.json()["detail"]) == (422, request_workflow.UNKNOWN_AGENT)
    assert reassign(client, registrar, 999999, colleague.id).status_code == 404


@pytest.mark.parametrize("status", [RequestStatus.EN_ATTENTE, RequestStatus.REFUSEE, RequestStatus.TERMINEE])
def test_only_requests_being_processed(client, db, registrar, colleague, status):
    request = create_request(db, colleague, RequestType.AUTRE, "Demande")
    request.status = status
    db.commit()
    assert reassign(client, registrar, request.id, colleague.id).status_code == 409


def test_list_of_active_agents(client, db, registrar, colleague, make_user):
    # « Alami » précède « Étudiant » quelle que soit la collation de PostgreSQL (« Nadia », non)
    colleague.full_name = "Alami Nadia"
    db.commit()
    make_user(email="ancien@usms.ac.ma", role=Role.SCOLARITE, is_active=False)
    agents = client.get("/api/requests/agents", headers=registrar).json()
    assert [agent["email"] for agent in agents] == ["nadia@usms.ac.ma", "scolarite@usms.ac.ma"]


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.GESTIONNAIRE, Role.ADMINISTRATEUR])
def test_other_roles_get_403(client, make_user, role):
    headers = headers_for(client, make_user, role)
    assert client.get("/api/requests/agents", headers=headers).status_code == 403
    assert reassign(client, headers, 1, 1).status_code == 403
