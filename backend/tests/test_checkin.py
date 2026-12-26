from datetime import timedelta

import pytest
from sqlalchemy import select, update

from src import jobs
from src.models.audit_log import AuditLog
from src.models.booking import Booking, BookingStatus
from src.models.notification import Notification
from src.models.user import Role
from src.models.waitlist import WaitlistEntry
from src.services import booking_notices, campus_clock, checkin_service
from tests.factories import booking_body, headers_for, make_booking_at, make_room, open_day, set_setting
from tests.helpers import reload_user


@pytest.fixture
def room(db):
    return make_room(db, code="C-001")


@pytest.fixture
def student(client, make_user):
    return headers_for(client, make_user, Role.ETUDIANT)


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


def started(db, room, minutes_ago, email="etudiant@usms.ac.ma", length=60, **options):
    start = campus_clock.now() - timedelta(minutes=minutes_ago)
    return make_booking_at(db, room, reload_user(db, email), start, start + timedelta(minutes=length), **options)


def check_in(client, headers, booking):
    return client.post(f"/api/bookings/{booking.id}/check-in", headers=headers)


def status_of(db, booking):
    db.expire_all()
    return db.get(Booking, booking.id).status


def notices(db):
    db.expire_all()
    return list(
        db.scalars(select(Notification).where(Notification.kind == "booking_no_show").order_by(Notification.id))
    )


def test_check_in_during_the_first_minutes_keeps_the_room(client, db, student, room):
    booking = started(db, room, 5)
    [mine] = client.get("/api/bookings/me", headers=student).json()["upcoming"]
    assert (mine["can_check_in"], mine["checked_in_at"]) == (True, None)
    limit = campus_clock.local(booking.start_at + timedelta(minutes=15))
    assert mine["check_in_until"][:5] == f"{limit:%H:%M}"

    body = check_in(client, student, booking).json()
    assert (body["can_check_in"], body["check_in_until"]) == (False, None)
    assert body["checked_in_at"] is not None
    assert checkin_service.release_no_shows(db, campus_clock.now() + timedelta(minutes=30)) == 0
    assert status_of(db, booking) == BookingStatus.CONFIRMEE
    assert db.scalar(select(AuditLog.actor_email).where(AuditLog.action == "BOOKING_CHECKED_IN")) == (
        "etudiant@usms.ac.ma"
    )


def test_refused_check_ins(client, db, student, teacher, room):
    early = started(db, room, -30)
    late = started(db, make_room(db, code="C-002"), 16)
    pending = started(db, make_room(db, code="C-003"), 2, status=BookingStatus.EN_ATTENTE)
    assert check_in(client, student, early).json()["detail"].startswith("La présence se confirme à partir de")
    assert check_in(client, student, late).json()["detail"].startswith("Trop tard")
    assert check_in(client, student, pending).json()["detail"] == checkin_service.NOT_CONFIRMED
    done = started(db, make_room(db, code="C-004"), 1)
    assert check_in(client, student, done).status_code == 200
    again = check_in(client, student, done)
    assert (again.status_code, again.json()["detail"]) == (409, checkin_service.ALREADY_CHECKED_IN)
    assert check_in(client, teacher, done).status_code == 404


def test_the_delay_is_read_from_the_settings(client, db, student, room):
    booking = started(db, room, 16)
    set_setting(db, "checkin_delay_minutes", 20)
    assert check_in(client, student, booking).status_code == 200


def test_without_check_in_the_room_is_released(client, db, student, teacher, room):
    booking = started(db, room, 15)
    db.add(
        WaitlistEntry(
            room=room,
            user=reload_user(db, "enseignant@usms.ac.ma"),
            start_at=booking.start_at,
            end_at=booking.end_at,
        )
    )
    db.commit()
    assert jobs.run(db)["salles libérées sans présence"] == 1
    assert status_of(db, booking) == BookingStatus.NON_HONOREE
    [notice] = notices(db)
    assert notice.title == "Réservation non honorée : salle C-001"
    assert "30 derniers jours : 1." in notice.body
    assert db.scalar(select(Notification.kind).where(Notification.kind == "waitlist_slot_free")) is not None
    assert client.get("/api/bookings/me", headers=student).json()["past"][0]["status"] == "non_honoree"
    assert jobs.run(db)["salles libérées sans présence"] == 0


def test_not_released_before_the_deadline(db, student, room):
    booking = started(db, room, 14)
    assert checkin_service.release_no_shows(db) == 0
    assert status_of(db, booking) == BookingStatus.CONFIRMEE


def test_a_booking_shorter_than_the_delay_is_released_at_its_end(db, student, room):
    set_setting(db, "checkin_delay_minutes", 120)
    started(db, room, 31, length=30)
    assert checkin_service.release_no_shows(db) == 1


def miss(db, room, count, email="etudiant@usms.ac.ma", days_ago=5):
    for index in range(count):
        started(db, room, days_ago * 1440 + index * 120, email, status=BookingStatus.NON_HONOREE)


def test_three_no_shows_in_thirty_days_suspend_the_student_for_seven_days(client, db, student, room):
    miss(db, room, 2)
    started(db, room, 20)
    now = campus_clock.now()
    checkin_service.release_no_shows(db, now)
    user = reload_user(db)
    assert user.booking_suspended_until == now + timedelta(days=7)
    [notice] = notices(db)
    assert notice.title.startswith("Droit de réserver suspendu jusqu'au")

    body = booking_body(room, open_day(2), "10:00", "11:00")
    refused = client.post("/api/bookings", json=body, headers=student)
    assert refused.status_code == 403
    assert refused.json()["detail"].startswith("Droit de réserver suspendu jusqu'au")

    user.booking_suspended_until = now - timedelta(minutes=1)
    db.commit()
    assert client.post("/api/bookings", json=body, headers=student).status_code == 201


def test_older_no_shows_do_not_count(db, student, room):
    miss(db, room, 2, days_ago=31)
    started(db, room, 20)
    checkin_service.release_no_shows(db)
    assert reload_user(db).booking_suspended_until is None


def test_teachers_are_told_but_never_suspended(db, teacher, room):
    miss(db, room, 2, "enseignant@usms.ac.ma")
    started(db, room, 20, "enseignant@usms.ac.ma")
    checkin_service.release_no_shows(db)
    assert reload_user(db, "enseignant@usms.ac.ma").booking_suspended_until is None
    assert len(notices(db)) == 1


def test_reminder_explains_the_check_in(db, student, room):
    booking = started(db, room, -30)
    booking_notices.reminder(db, booking, 60)
    db.commit()
    assert "confirmez votre présence" in db.scalar(select(Notification.body))


def test_no_show_rate_on_the_dashboard(client, db, make_user, student, room):
    now = campus_clock.now()
    started(db, room, 10)
    started(db, room, 200, status=BookingStatus.NON_HONOREE)
    present = [started(db, room, minutes).id for minutes in (400, 600, 800)]
    db.execute(update(Booking).where(Booking.id.in_(present)).values(checked_in_at=now))
    db.commit()
    manager = headers_for(client, make_user, Role.GESTIONNAIRE)
    body = client.get("/api/stats/occupation", params={"weeks": 2}, headers=manager).json()["no_show"]
    assert body == {"available": True, "rate": 0.25, "message": None, "no_shows": 1, "started": 4}


def test_gestionnaire_cannot_check_in(client, db, make_user, student, room):
    booking = started(db, room, 1)
    assert check_in(client, headers_for(client, make_user, Role.GESTIONNAIRE), booking).status_code == 403
