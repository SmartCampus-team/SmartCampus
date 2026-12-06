"""Compléter sa demande (SC-42 : EF-REQ-06, RG-13, RG-16)."""

import pytest
from sqlalchemy import func, select

from src.models.admin_request import AdminRequest, RequestType
from src.models.attachment import Attachment
from src.models.user import Role
from src.services.attachment_service import BAD_TYPE, TOO_MANY
from src.services.request_service import create_request
from src.services.request_workflow import COMPLETE_EMPTY
from tests.factories import headers_for
from tests.helpers import auth_header, login, reload_user

PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def owner(client, make_user):
    make_user(email="hiba@usms.ac.ma")
    return auth_header(login(client, "hiba@usms.ac.ma").json()["access_token"])


@pytest.fixture
def request_(db, owner):
    return create_request(db, reload_user(db, "hiba@usms.ac.ma"), RequestType.CERTIFICAT_REUSSITE, "Première année")


@pytest.fixture
def waiting(client, registrar, request_):
    client.post(f"/api/requests/{request_.id}/take", headers=registrar)
    client.post(f"/api/requests/{request_.id}/ask-info", headers=registrar, json={"comment": "Joignez le relevé."})
    return request_


def complete(client, headers, request_id, message=None, file=None):
    data = {"message": message} if message is not None else {}
    files = {"file": file} if file else None
    return client.post(f"/api/requests/{request_id}/complete", headers=headers, data=data, files=files)


def status_of(db, request_id):
    db.expire_all()
    return db.get(AdminRequest, request_id).status.value


def test_message_resumes_processing(client, owner, waiting):
    response = complete(client, owner, waiting.id, "  Voici mon relevé du semestre 2.  ")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "en_cours"
    line = body["history"][0]
    assert (line["from_status"], line["to_status"]) == ("infos_demandees", "en_cours")
    assert (line["comment"], line["author"]["role"]) == ("Voici mon relevé du semestre 2.", "etudiant")


def test_file_alone_resumes_processing(client, owner, waiting):
    body = complete(client, owner, waiting.id, file=("releve.pdf", PDF, "application/pdf")).json()
    assert body["status"] == "en_cours"
    assert [item["filename"] for item in body["attachments"]] == ["releve.pdf"]
    assert body["history"][0]["comment"] == "Pièce jointe : « releve.pdf »"


def test_message_and_file(client, owner, waiting):
    body = complete(client, owner, waiting.id, "Le voici.", ("releve.pdf", PDF, "application/pdf")).json()
    assert body["history"][0]["comment"] == "Le voici.\nPièce jointe : « releve.pdf »"


@pytest.mark.parametrize("message", [None, "", "   "])
def test_nothing_to_send(client, db, owner, waiting, message):
    response = complete(client, owner, waiting.id, message)
    assert (response.status_code, response.json()["detail"]) == (422, COMPLETE_EMPTY)
    assert status_of(db, waiting.id) == "infos_demandees"


def test_refused_file_changes_nothing(client, db, owner, waiting):
    response = complete(client, owner, waiting.id, "Le voici.", ("releve.pdf", b"pas un pdf", "application/pdf"))
    assert (response.status_code, response.json()["detail"]) == (415, BAD_TYPE.format(name="releve.pdf"))
    assert status_of(db, waiting.id) == "infos_demandees"
    assert db.scalar(select(func.count()).select_from(Attachment)) == 0


def test_attachment_limit_still_applies(client, db, owner, waiting):
    request = db.get(AdminRequest, waiting.id)
    for index in range(3):
        attachment = Attachment(filename=f"{index}.pdf", content_type="application/pdf", size=len(PDF), content=PDF)
        attachment.request_id, attachment.uploaded_by_id = request.id, request.student_id
        db.add(attachment)
    db.commit()
    response = complete(client, owner, waiting.id, file=("quatre.pdf", PDF, "application/pdf"))
    assert (response.status_code, response.json()["detail"]) == (409, TOO_MANY)


@pytest.mark.parametrize("step", ["en_attente", "en_cours"])
def test_other_status_is_refused(client, db, owner, registrar, request_, step):
    if step == "en_cours":
        client.post(f"/api/requests/{request_.id}/take", headers=registrar)
    label = {"en_attente": "En attente", "en_cours": "En cours de traitement"}[step]
    response = complete(client, owner, request_.id, "Le voici.")
    assert (response.status_code, response.json()["detail"]) == (
        409,
        f"Votre demande n'attend pas de compléments : elle est « {label} ».",
    )
    assert status_of(db, request_.id) == step


def test_other_student_gets_404(client, make_user, waiting):
    make_user(email="karim@usms.ac.ma")
    other = auth_header(login(client, "karim@usms.ac.ma").json()["access_token"])
    assert complete(client, other, waiting.id, "Le voici.").status_code == 404


def test_registrar_cannot_complete(client, registrar, waiting):
    assert complete(client, registrar, waiting.id, "Le voici.").status_code == 403


def test_message_is_limited(client, owner, waiting):
    assert complete(client, owner, waiting.id, "x" * 2001).status_code == 422
