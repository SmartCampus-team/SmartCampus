"""Centre de notifications (SC-46 : EF-NOTIF-05) et service commun d'envoi."""

import logging

import pytest
from sqlalchemy import select

from src.config import settings
from src.models.notification import Notification
from src.models.user import Role
from src.services import mail_service, notification_service
from tests.factories import headers_for
from tests.helpers import auth_header, login, reload_user


@pytest.fixture
def me(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def other(client, make_user):
    make_user(email="autre@usms.ac.ma")
    return auth_header(login(client, "autre@usms.ac.ma").json()["access_token"])


def notify(db, email, title="Réservation confirmée", link="/reservations", commit=True):
    user = reload_user(db, email)
    notification = notification_service.notify(db, user, "test", title, "A-101, lundi 10:00–12:00.", link)
    if commit:
        db.commit()
    return notification


def test_notification_is_written_and_mailed_after_commit(db, me):
    notification = notify(db, "enseignant@usms.ac.ma", commit=False)
    assert mail_service.OUTBOX == []  # rien ne part avant la validation de l'action
    db.commit()
    [mail] = mail_service.OUTBOX
    assert (mail.to, mail.subject) == ("enseignant@usms.ac.ma", "Réservation confirmée")
    assert "Bonjour Étudiant Test," in mail.body and "A-101, lundi 10:00–12:00." in mail.body
    assert mail.body.rstrip().endswith(f"{settings.frontend_url}/#/reservations")
    assert db.get(Notification, notification.id).read_at is None


def test_rolled_back_action_sends_nothing(db, me):
    notify(db, "enseignant@usms.ac.ma", commit=False)
    db.rollback()
    db.commit()
    assert mail_service.OUTBOX == []
    assert db.scalars(select(Notification)).all() == []


def test_smtp_failure_keeps_the_notification_and_is_logged(db, me, monkeypatch, caplog):
    monkeypatch.setattr(settings, "mail_backend", "smtp")
    monkeypatch.setattr(settings, "smtp_port", 1)  # aucun serveur ne répond sur ce port
    with caplog.at_level(logging.ERROR, logger="smartcampus.notifications"):
        notification = notify(db, "enseignant@usms.ac.ma")
    assert db.get(Notification, notification.id) is not None
    assert "non envoyée par e-mail à enseignant@usms.ac.ma" in caplog.text


def test_list_newest_first_with_unread_count(client, db, me):
    notify(db, "enseignant@usms.ac.ma", "Première")
    notify(db, "enseignant@usms.ac.ma", "Deuxième", link=None)
    body = client.get("/api/notifications", headers=me).json()
    assert [item["title"] for item in body["items"]] == ["Deuxième", "Première"]
    assert body["items"][0]["link"] is None and body["items"][1]["link"] == "/reservations"
    assert body["unread"] == 2
    assert client.get("/api/notifications/unread-count", headers=me).json() == {"unread": 2}


def test_limit(client, db, me):
    for index in range(3):
        notify(db, "enseignant@usms.ac.ma", f"N{index}")
    assert len(client.get("/api/notifications?limit=2", headers=me).json()["items"]) == 2
    assert client.get("/api/notifications?limit=0", headers=me).status_code == 422


def test_opening_marks_read(client, db, me):
    notification = notify(db, "enseignant@usms.ac.ma")
    first = client.post(f"/api/notifications/{notification.id}/read", headers=me).json()
    assert first["read_at"] is not None
    again = client.post(f"/api/notifications/{notification.id}/read", headers=me).json()
    assert again["read_at"] == first["read_at"]  # la date de lecture ne change plus
    assert client.get("/api/notifications/unread-count", headers=me).json() == {"unread": 0}


def test_mark_all_read(client, db, me, other):
    notify(db, "enseignant@usms.ac.ma")
    notify(db, "enseignant@usms.ac.ma")
    notify(db, "autre@usms.ac.ma")
    assert client.post("/api/notifications/read-all", headers=me).json() == {"unread": 0}
    assert client.get("/api/notifications/unread-count", headers=other).json() == {"unread": 1}


def test_i_only_see_and_open_my_own(client, db, me, other):
    mine = notify(db, "enseignant@usms.ac.ma")
    notify(db, "autre@usms.ac.ma", "Pour l'autre")
    assert [item["title"] for item in client.get("/api/notifications", headers=me).json()["items"]] == [
        "Réservation confirmée"
    ]
    assert client.post(f"/api/notifications/{mine.id}/read", headers=other).status_code == 404
    assert client.post("/api/notifications/9999/read", headers=me).status_code == 404


def test_login_required(client):
    assert client.get("/api/notifications").status_code == 401
