"""Informer l'étudiant de chaque étape de sa demande (SC-49 : EF-NOTIF-07, RG-15)."""

import pytest
from sqlalchemy import select

from src.models.notification import Notification
from src.models.user import Role
from src.services import mail_service
from tests.factories import headers_for
from tests.helpers import auth_header, login

PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n%%EOF\n"


@pytest.fixture
def student(client, make_user):
    make_user(email="salma@usms.ac.ma")
    return auth_header(login(client, "salma@usms.ac.ma").json()["access_token"])


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


@pytest.fixture
def deposited(client, student):
    body = {"request_type": "attestation_scolarite", "description": "Pour la bourse"}
    return client.post("/api/requests", json=body, headers=student).json()


def student_notifications(db):
    return db.scalars(select(Notification).order_by(Notification.id)).all()


def test_deposit_confirms_the_number(db, deposited):
    [mail] = mail_service.OUTBOX
    assert mail.to == "salma@usms.ac.ma"
    assert mail.subject == f"Demande {deposited['number']} déposée"
    assert f"enregistrée sous le numéro {deposited['number']}" in mail.body
    [notification] = student_notifications(db)
    assert (notification.kind, notification.link) == ("request_deposited", f"/demandes/{deposited['id']}")


def test_each_transition_gives_the_status_and_the_comment(client, db, registrar, deposited):
    request_id = deposited["id"]
    mail_service.OUTBOX.clear()
    client.post(f"/api/requests/{request_id}/take", headers=registrar)
    client.post(f"/api/requests/{request_id}/ask-info", json={"comment": "Joignez votre carte."}, headers=registrar)
    subjects = [mail.subject for mail in mail_service.OUTBOX]
    number = deposited["number"]
    assert subjects == [
        f"Demande {number} : En cours de traitement",
        f"Demande {number} : Informations complémentaires demandées",
    ]
    assert "Commentaire de la scolarité :\nJoignez votre carte." in mail_service.OUTBOX[1].body
    assert "Commentaire" not in mail_service.OUTBOX[0].body
    links = {notification.link for notification in student_notifications(db)}
    assert links == {f"/demandes/{request_id}"}


def test_decision_and_closing(client, registrar, deposited):
    request_id = deposited["id"]
    client.post(f"/api/requests/{request_id}/take", headers=registrar)
    mail_service.OUTBOX.clear()
    client.post(f"/api/requests/{request_id}/accept", json={"comment": "Prête au guichet."}, headers=registrar)
    client.post(f"/api/requests/{request_id}/close", headers=registrar)
    first, second = mail_service.OUTBOX
    assert first.subject.endswith(": Acceptée") and "Prête au guichet." in first.body
    assert second.subject.endswith(": Terminée")


def test_refusal_reason_reaches_the_student(client, registrar, deposited):
    request_id = deposited["id"]
    client.post(f"/api/requests/{request_id}/take", headers=registrar)
    mail_service.OUTBOX.clear()
    client.post(f"/api/requests/{request_id}/refuse", json={"comment": "Hors délai."}, headers=registrar)
    [mail] = mail_service.OUTBOX
    assert mail.subject.endswith(": Refusée") and "Hors délai." in mail.body


def test_students_own_complement_sends_nothing(client, student, registrar, deposited):
    request_id = deposited["id"]
    client.post(f"/api/requests/{request_id}/take", headers=registrar)
    client.post(f"/api/requests/{request_id}/ask-info", json={"comment": "Pièce manquante"}, headers=registrar)
    mail_service.OUTBOX.clear()
    response = client.post(f"/api/requests/{request_id}/complete", data={"message": "Voici."}, headers=student)
    assert response.json()["status"] == "en_cours"
    assert mail_service.OUTBOX == []


def test_refused_transition_sends_nothing(client, registrar, deposited):
    mail_service.OUTBOX.clear()
    assert client.post(f"/api/requests/{deposited['id']}/close", headers=registrar).status_code == 409
    assert mail_service.OUTBOX == []


def test_attachment_upload_sends_nothing(client, student, deposited):
    mail_service.OUTBOX.clear()
    files = {"file": ("carte.pdf", PDF, "application/pdf")}
    assert client.post(f"/api/requests/{deposited['id']}/attachments", files=files, headers=student).status_code == 201
    assert mail_service.OUTBOX == []
