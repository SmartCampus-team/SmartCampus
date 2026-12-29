import threading
from datetime import time, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import select

from src.models.audit_log import AuditLog
from src.models.booking import Booking, BookingStatus
from src.models.notification import Notification
from src.models.room import RoomType
from src.models.user import Role
from src.models.waitlist import WaitlistEntry
from src.services import booking_service, campus_clock, mail_service, priority_service
from tests.factories import booking_body, headers_for, make_blocking, make_booking, make_booking_at, make_room, open_day
from tests.helpers import auth_header, login, reload_user

URL = "/api/bookings"


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def student(make_user):
    return make_user()


@pytest.fixture
def room(db):
    return make_room(db, code="A-101")


@pytest.fixture
def day():
    return open_day(2)


def book(client, headers, room, day, start="10:00", end="12:00", priority=True):
    return client.post(URL, json={**booking_body(room, day, start, end), "priority": priority}, headers=headers)


def status_of(db, booking):
    db.expire_all()
    return db.get(Booking, booking.id).status


def displaced_notices(db):
    return db.scalars(select(Notification).where(Notification.kind == "booking_displaced")).all()


def test_teacher_takes_the_room_of_a_student(client, db, teacher, student, room, day):
    booking = make_booking(db, room, student, day, time(10), time(12))
    response = book(client, teacher, room, day)
    assert (response.status_code, response.json()["status"]) == (201, "confirmee")

    assert status_of(db, booking) == BookingStatus.ANNULEE
    cancelled = client.get(f"{URL}/me", headers=auth_header(login(client).json()["access_token"])).json()["cancelled"]
    assert [item["cancel_reason"] for item in cancelled] == [priority_service.DISPLACED]
    [line] = db.scalars(select(AuditLog).where(AuditLog.action == "BOOKING_CANCELLED")).all()
    assert line.actor_email == "enseignant@usms.ac.ma" and line.target.endswith("(priorité enseignant)")


def test_student_is_notified_with_the_rooms_free_on_his_slot(client, db, teacher, student, room, day):
    make_booking(db, room, student, day, time(10), time(12), participants=20)
    make_room(db, code="A-102", capacity=25)
    make_room(db, code="C-001", capacity=8)  # trop petite
    make_room(db, code="AMPHI-A", room_type=RoomType.AMPHITHEATRE, capacity=200)  # interdit aux étudiants
    busy = make_room(db, code="A-103")  # libre pour l'enseignant (11:00) mais pas sur tout le créneau de l'étudiant
    make_booking(db, busy, student, day, time(10), time(11))
    mail_service.OUTBOX.clear()
    assert book(client, teacher, room, day, "11:00", "12:00").status_code == 201

    [notice] = displaced_notices(db)
    assert notice.user_id == student.id
    assert notice.title == "Réservation annulée : salle A-101 attribuée à un enseignant"
    assert "- A-102 (Bâtiment A), 25 places" in notice.body
    assert not any(code in notice.body for code in ("C-001", "AMPHI-A", "A-103"))
    assert "enseignant@usms.ac.ma" not in notice.body
    link = urlsplit(notice.link)
    assert link.path == "/salles"
    assert parse_qs(link.query) == {
        "date": [day.isoformat()],
        "debut": ["10:00"],
        "fin": ["12:00"],
        "participants": ["20"],
    }
    [mail] = [mail for mail in mail_service.OUTBOX if mail.to == "etudiant@usms.ac.ma"]
    assert mail.subject == notice.title


def test_student_is_told_when_no_other_room_is_free(client, db, teacher, student, room, day):
    make_booking(db, room, student, day, time(10), time(12))
    book(client, teacher, room, day)
    assert "Aucune autre salle assez grande n'est libre" in displaced_notices(db)[0].body


def test_every_student_on_the_slot_is_displaced(client, db, teacher, student, make_user, room, day):
    other = make_user(email="etudiant2@usms.ac.ma")
    first = make_booking(db, room, student, day, time(9), time(11))
    second = make_booking(db, room, other, day, time(11), time(12))
    later = make_booking(db, room, other, day, time(12), time(13))
    assert book(client, teacher, room, day).status_code == 201
    assert [status_of(db, item) for item in (first, second, later)] == ["annulee", "annulee", "confirmee"]
    assert {notice.user_id for notice in displaced_notices(db)} == {student.id, other.id}


def test_without_the_confirmation_nothing_changes(client, db, teacher, student, room, day):
    booking = make_booking(db, room, student, day, time(10), time(12))
    response = book(client, teacher, room, day, priority=False)
    assert (response.status_code, response.json()["detail"]) == (409, booking_service.SLOT_TAKEN)
    assert status_of(db, booking) == BookingStatus.CONFIRMEE and displaced_notices(db) == []


def test_conflict_route_says_when_the_room_can_be_taken(client, db, teacher, student, room, day):
    make_booking(db, room, student, day, time(10), time(11))
    make_booking(db, room, reload_user(db, "enseignant@usms.ac.ma"), day, time(11), time(12))
    params = {"room_id": room.id, "date": day.isoformat(), "start": "10:00", "end": "12:00"}
    occupied = client.get(f"{URL}/conflict", params=params, headers=teacher).json()["occupied"]
    assert [slot["can_take"] for slot in occupied] == [True, False]


@pytest.mark.parametrize("obstacle", ["enseignant", "blocage"])
def test_one_other_obstacle_protects_the_student_too(client, db, teacher, student, make_user, room, day, obstacle):
    booking = make_booking(db, room, student, day, time(10), time(11))
    if obstacle == "enseignant":
        make_booking(db, room, make_user(email="prof2@usms.ac.ma", role=Role.ENSEIGNANT), day, time(11), time(12))
    else:
        make_blocking(db, room, day, time(11), time(12))
    assert book(client, teacher, room, day).status_code == 409
    assert status_of(db, booking) == BookingStatus.CONFIRMEE and displaced_notices(db) == []


def test_a_student_never_has_priority(client, db, teacher, student, make_user, room, day):
    make_user(email="etudiant2@usms.ac.ma")
    other = auth_header(login(client, "etudiant2@usms.ac.ma").json()["access_token"])
    make_booking(db, room, student, day, time(10), time(12))
    make_booking(db, room, reload_user(db, "enseignant@usms.ac.ma"), day, time(14), time(16))
    assert book(client, other, room, day).status_code == 409
    assert book(client, other, room, day, "14:00", "16:00").status_code == 409


def test_a_booking_already_started_is_kept(db, student, make_user, room):
    teacher = make_user(email="prof@usms.ac.ma", role=Role.ENSEIGNANT)
    now = campus_clock.now()
    booking = make_booking_at(db, room, student, now - timedelta(minutes=10), now + timedelta(hours=1))
    assert not priority_service.can_take(teacher, booking, now)
    assert priority_service.can_take(teacher, booking, now - timedelta(minutes=20))
    assert priority_service.displaceable(db, teacher, room, now, now + timedelta(hours=1), now) == []


def test_teacher_moves_a_booking_onto_a_student_slot(client, db, teacher, student, room, day):
    booking = make_booking(db, room, student, day, time(10), time(12))
    mine = make_booking(db, room, reload_user(db, "enseignant@usms.ac.ma"), day, time(14), time(16))
    body = {"start": "10:00", "end": "12:00"}
    assert client.patch(f"{URL}/{mine.id}", json=body, headers=teacher).status_code == 409
    assert client.patch(f"{URL}/{mine.id}", json={**body, "priority": True}, headers=teacher).status_code == 200
    assert status_of(db, booking) == BookingStatus.ANNULEE and len(displaced_notices(db)) == 1


def test_weekly_series_takes_the_student_slots(client, db, teacher, student, room, day):
    booking = make_booking(db, room, student, day, time(10), time(11))
    body = booking_body(room, day, "10:00", "12:00") | {"until": (day + timedelta(days=14)).isoformat()}
    preview = client.post(f"{URL}/series/preview", json=body, headers=teacher).json()
    assert [(item["available"], item["priority"]) for item in preview["occurrences"]] == [
        (True, True),
        (True, False),
        (True, False),
    ]
    assert status_of(db, booking) == BookingStatus.CONFIRMEE  # l'aperçu ne change rien
    created = client.post(f"{URL}/series", json=body, headers=teacher)
    assert (created.status_code, len(created.json()["created"])) == (201, 3)
    assert status_of(db, booking) == BookingStatus.ANNULEE and len(displaced_notices(db)) == 1


def test_waiting_list_hears_about_the_part_left_free(client, db, teacher, student, make_user, room, day):
    waiting = make_user(email="attente@usms.ac.ma")
    make_booking(db, room, student, day, time(10), time(12))
    for start, end in ((time(10), time(11)), (time(11), time(12))):
        slot = {"start_at": campus_clock.at(day, start), "end_at": campus_clock.at(day, end)}
        db.add(WaitlistEntry(user_id=waiting.id, room_id=room.id, **slot))
    db.commit()
    assert book(client, teacher, room, day, "11:00", "12:00").status_code == 201
    [notice] = db.scalars(select(Notification).where(Notification.kind == "waitlist_slot_free")).all()
    assert "10:00 – 11:00" in notice.body


def test_two_teachers_at_once_only_one_takes_the_room(client, db, teacher, student, make_user, room, day):
    make_booking(db, room, student, day, time(10), time(12))
    make_user(email="prof2@usms.ac.ma", role=Role.ENSEIGNANT)
    other = auth_header(login(client, "prof2@usms.ac.ma").json()["access_token"])
    codes: list[int] = []
    barrier = threading.Barrier(2)

    def run(headers):
        barrier.wait()
        codes.append(book(client, headers, room, day).status_code)

    threads = [threading.Thread(target=run, args=(headers,)) for headers in (teacher, other)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == [201, 409]
    assert len(displaced_notices(db)) == 1
