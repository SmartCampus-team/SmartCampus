import pytest
from sqlalchemy import select

from src.config import settings
from src.models.notification import Notification
from src.models.user import NotificationChannel, Role
from src.services import mail_service, notification_service
from tests.factories import booking_body, headers_for, make_room, open_day
from tests.helpers import reload_user

TEACHER = "enseignant@usms.ac.ma"


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


def choose(client, headers, channel):
    response = client.patch("/api/me", json={"notification_channel": channel}, headers=headers)
    assert response.status_code == 200


def book(client, db, headers):
    room = make_room(db)
    body = booking_body(room, open_day(2), "10:00", "11:00")
    assert client.post("/api/bookings", json=body, headers=headers).status_code == 201


def in_app(db):
    db.expire_all()
    return list(db.scalars(select(Notification)))


def test_both_channels_by_default(client, db, teacher):
    assert reload_user(db, TEACHER).notification_channel == NotificationChannel.LES_DEUX
    book(client, db, teacher)
    assert (len(in_app(db)), len(mail_service.OUTBOX)) == (1, 1)


def test_mail_only(client, db, teacher):
    choose(client, teacher, "email")
    book(client, db, teacher)
    assert (len(in_app(db)), len(mail_service.OUTBOX)) == (0, 1)
    assert client.get("/api/notifications/unread-count", headers=teacher).json() == {"unread": 0}


def test_application_only(client, db, teacher):
    choose(client, teacher, "application")
    book(client, db, teacher)
    assert (len(in_app(db)), len(mail_service.OUTBOX)) == (1, 0)


def test_the_choice_applies_from_the_next_notification(client, db, teacher):
    user = reload_user(db, TEACHER)
    for channel, expected in (("application", (1, 0)), ("email", (1, 1)), ("les_deux", (2, 2))):
        choose(client, teacher, channel)
        user = reload_user(db, TEACHER)
        notification_service.notify(db, user, "test", "Titre", "Texte")
        db.commit()
        assert (len(in_app(db)), len(mail_service.OUTBOX)) == expected


def test_failed_mail_is_kept_in_the_application(client, db, teacher, monkeypatch):
    choose(client, teacher, "email")
    monkeypatch.setattr(settings, "mail_backend", "smtp")
    monkeypatch.setattr(settings, "smtp_port", 1)
    notification_service.notify(db, reload_user(db, TEACHER), "test", "Salle bloquée", "Texte", "/reservations")
    db.commit()
    [notification] = in_app(db)
    assert (notification.title, notification.link) == ("Salle bloquée", "/reservations")


def test_password_reset_is_always_mailed(client, teacher):
    choose(client, teacher, "application")
    client.post("/api/auth/password/forgot", json={"email": TEACHER})
    assert [mail.to for mail in mail_service.OUTBOX] == [TEACHER]
