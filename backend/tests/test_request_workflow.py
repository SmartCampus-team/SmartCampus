"""Prendre en charge une demande et machine à états du tableau 13 (SC-38 : EF-REQ-09, RG-13)."""

import itertools
import threading

import pytest

from src.database import SessionLocal
from src.models.admin_request import AdminRequest, RequestStatus, RequestType
from src.models.user import Role, User
from src.services import request_workflow
from src.services.common import ServiceError
from src.services.request_service import create_request
from tests.factories import headers_for
from tests.helpers import reload_user

S = RequestStatus
ALLOWED = {
    (S.EN_ATTENTE, S.EN_COURS),
    (S.EN_COURS, S.ACCEPTEE),
    (S.EN_COURS, S.REFUSEE),
    (S.EN_COURS, S.INFOS_DEMANDEES),
    (S.INFOS_DEMANDEES, S.EN_COURS),
    (S.ACCEPTEE, S.TERMINEE),
}
FORBIDDEN = [(a, b) for a, b in itertools.product(S, S) if a != b and (a, b) not in ALLOWED]


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def request_(db, make_user):
    student = make_user(email="amine@usms.ac.ma")
    return create_request(db, student, RequestType.ATTESTATION_SCOLARITE, "Attestation pour la bourse")


def take(client, headers, request_id):
    return client.post(f"/api/requests/{request_id}/take", headers=headers)


def test_registrar_takes_a_pending_request(client, db, registrar, request_):
    before = request_.updated_at
    response = take(client, registrar, request_.id)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "en_cours"
    assert body["agent"]["email"] == "scolarite@usms.ac.ma"

    db.expire_all()
    stored = db.get(AdminRequest, request_.id)
    assert stored.agent_id == reload_user(db, "scolarite@usms.ac.ma").id
    assert stored.updated_at > before  # la date de mise à jour change à chaque transition


def test_taking_twice_is_refused(client, registrar, request_):
    take(client, registrar, request_.id)
    response = take(client, registrar, request_.id)
    assert response.status_code == 409
    assert response.json()["detail"] == "La demande est déjà « En cours de traitement »."


@pytest.mark.parametrize(("current", "target"), FORBIDDEN, ids=[f"{a}->{b}" for a, b in FORBIDDEN])
def test_transition_absent_from_table_13_is_refused(db, make_user, request_, current, target):
    agent = make_user(email="agent@usms.ac.ma", role=Role.SCOLARITE)
    request_.status = current
    db.commit()
    with pytest.raises(ServiceError) as error:
        request_workflow.transition(db, request_, target, agent)
    assert error.value.status == 409
    assert error.value.message.startswith("Transition impossible")
    db.refresh(request_)
    assert request_.status == current


def test_pending_to_accepted_message(db, make_user, request_):
    agent = make_user(email="agent@usms.ac.ma", role=Role.SCOLARITE)
    with pytest.raises(ServiceError) as error:
        request_workflow.transition(db, request_, S.ACCEPTEE, agent)
    assert error.value.message == "Transition impossible : « En attente » → « Acceptée »."


@pytest.mark.parametrize(("current", "target"), sorted(ALLOWED))
def test_every_transition_of_table_13_is_allowed(db, make_user, request_, current, target):
    agent = make_user(email="agent@usms.ac.ma", role=Role.SCOLARITE)
    request_.status = current
    db.commit()
    request_workflow.transition(db, request_, target, agent)
    assert request_.status == target


def test_refused_and_finished_are_final(db):
    assert request_workflow.TRANSITIONS[S.REFUSEE] == frozenset()
    assert request_workflow.TRANSITIONS[S.TERMINEE] == frozenset()


def test_two_agents_taking_at_once_only_one_succeeds(db, make_user, request_):
    agents = [make_user(email=f"agent{n}@usms.ac.ma", role=Role.SCOLARITE) for n in (1, 2)]
    barrier = threading.Barrier(2)
    results: list[str] = []

    def attempt(agent_id: int) -> None:
        with SessionLocal() as session:
            agent = session.get(User, agent_id)
            barrier.wait()
            try:
                request_workflow.take(session, agent, request_.id)
                results.append("prise")
            except ServiceError as error:
                results.append(str(error.status))

    threads = [threading.Thread(target=attempt, args=(agent.id,)) for agent in agents]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert sorted(results) == ["409", "prise"]


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.GESTIONNAIRE])
def test_only_the_registrar_takes_a_request(client, make_user, request_, role):
    assert take(client, headers_for(client, make_user, role), request_.id).status_code == 403


def test_unknown_request_is_not_found(client, registrar, request_):
    assert take(client, registrar, request_.id + 1000).status_code == 404
