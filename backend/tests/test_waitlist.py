from datetime import time, timedelta

import pytest
from sqlalchemy import select

from src.models.booking import BookingStatus
from src.models.notification import Notification
from src.models.room import RoomStatus, RoomType
from src.models.user import Role
from src.models.waitlist import WaitlistEntry
from src.services import approval_service, booking_service, campus_clock, waitlist_service
from tests.factories import (
    booking_body,
    headers_for,
    make_blocking,
    make_booking,
    make_booking_at,
    make_room,
    open_day,
)
from tests.helpers import auth_header, login, reload_user

URL = "/api/waitlist"
DAY = 3


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def student(client, make_user):
    return headers_for(client, make_user, Role.ETUDIANT)


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def room(db):
    return make_room(db, code="A-101")


@pytest.fixture
def booking(db, teacher, room):
    return make_booking(db, room, reload_user(db, "enseignant@usms.ac.ma"), open_day(DAY), time(10), time(12))


def join(client, headers, room, start="10:00", end="12:00", day=None):
    body = {"room_id": room.id, "date": (day or open_day(DAY)).isoformat(), "start": start, "end": end}
    return client.post(URL, json=body, headers=headers)


def notices(db):
    db.expire_all()
    return list(db.scalars(select(Notification).where(Notification.kind == "waitlist_slot_free")))


def test_join_see_and_leave(client, student, room, booking):
    created = join(client, student, room)
    assert created.status_code == 201
    [entry] = client.get(f"{URL}/me", headers=student).json()
    assert (entry["room"]["code"], entry["start"], entry["end"], entry["notified_at"]) == (
        "A-101",
        "10:00:00",
        "12:00:00",
        None,
    )
    assert client.delete(f"{URL}/{entry['id']}", headers=student).status_code == 204
    assert client.get(f"{URL}/me", headers=student).json() == []


def test_joining_is_not_a_booking(client, student, room, booking):
    join(client, student, room)
    assert client.get("/api/bookings/me", headers=student).json()["upcoming"] == []


def test_every_waiting_user_is_told_when_the_booking_is_cancelled(client, db, student, teacher, make_user, room, booking):
    make_user(email="salma@usms.ac.ma")
    salma = auth_header(login(client, "salma@usms.ac.ma").json()["access_token"])
    join(client, student, room)
    join(client, salma, room, "10:30", "11:30")
    assert client.post(f"/api/bookings/{booking.id}/cancel", headers=teacher).status_code == 200
    told = notices(db)
    assert {notice.user_id for notice in told} == {
        reload_user(db).id,
        reload_user(db, "salma@usms.ac.ma").id,
    }
    assert told[0].title == "Créneau libéré : salle A-101"
    assert told[0].link == f"/salles/{room.id}?date={open_day(DAY).isoformat()}"
    assert "le premier qui réserve" in told[0].body

    first = client.post("/api/bookings", json=booking_body(room, open_day(DAY), "10:00", "12:00"), headers=salma)
    second = client.post("/api/bookings", json=booking_body(room, open_day(DAY), "10:00", "12:00"), headers=student)
    assert (first.status_code, second.status_code) == (201, 409)
    assert client.get(f"{URL}/me", headers=salma).json() == []
    assert client.get(f"{URL}/me", headers=student).json()[0]["notified_at"] is not None


def test_slot_still_partly_taken_tells_nobody(client, db, student, teacher, make_user, room, booking):
    other = make_user(email="autre@usms.ac.ma", role=Role.ENSEIGNANT)
    make_booking(db, room, other, open_day(DAY), time(12), time(13))
    join(client, student, room, "11:00", "13:00")
    client.post(f"/api/bookings/{booking.id}/cancel", headers=teacher)
    assert notices(db) == []


def test_blocked_slot_tells_nobody(client, db, student, teacher, room, booking):
    join(client, student, room)
    make_blocking(db, room, open_day(DAY), time(11), time(12))
    client.post(f"/api/bookings/{booking.id}/cancel", headers=teacher)
    assert notices(db) == []


def test_moved_booking_frees_its_old_slot(client, db, student, teacher, room, booking):
    join(client, student, room)
    moved = client.patch(f"/api/bookings/{booking.id}", json={"start": "14:00", "end": "16:00"}, headers=teacher)
    assert moved.status_code == 200
    assert len(notices(db)) == 1


def test_rejected_and_undecided_requests_free_the_slot(client, db, make_user, teacher, manager):
    amphi = make_room(db, code="AMPHI-A", room_type=RoomType.AMPHITHEATRE, capacity=200)
    other = make_user(email="autre@usms.ac.ma", role=Role.ENSEIGNANT)
    for hour in (8, 14):
        make_booking(db, amphi, other, open_day(DAY), time(hour), time(hour + 2), status=BookingStatus.EN_ATTENTE)
        assert join(client, teacher, amphi, f"{hour:02d}:00", f"{hour + 2:02d}:00").status_code == 201
    first, second = client.get("/api/bookings/pending", headers=manager).json()
    client.post(f"/api/bookings/{first['id']}/reject", json={"reason": "Jury"}, headers=manager)
    assert len(notices(db)) == 1
    before = campus_clock.at(open_day(DAY), time(14)) - timedelta(hours=10)
    assert approval_service.refuse_undecided(db, before) == 1
    assert len(notices(db)) == 2


def test_cancelled_series_frees_each_session(client, db, student, teacher, room):
    body = {
        **booking_body(room, open_day(DAY), "10:00", "11:00"),
        "until": (open_day(DAY) + timedelta(days=14)).isoformat(),
    }
    series = client.post("/api/bookings/series", json=body, headers=teacher).json()
    join(client, student, room, "10:00", "11:00")
    client.post(f"/api/bookings/series/{series['series_id']}/cancel", headers=teacher)
    assert len(notices(db)) == 1


def test_started_slot_is_announced_for_the_rest_of_the_time(db, make_user, room):
    waiting, holder = make_user(email="salma@usms.ac.ma"), make_user(email="prof@usms.ac.ma", role=Role.ENSEIGNANT)
    now = campus_clock.now()
    booking = make_booking_at(db, room, holder, now - timedelta(minutes=20), now + timedelta(minutes=100))
    db.add(WaitlistEntry(room=room, user=waiting, start_at=booking.start_at, end_at=booking.end_at))
    booking.status = BookingStatus.NON_HONOREE
    assert waitlist_service.slot_freed(db, room, booking.start_at, booking.end_at) == 1
    db.commit()
    assert "déjà commencé" in notices(db)[0].body


def test_room_out_of_service_tells_nobody(client, db, student, manager, room, booking):
    join(client, student, room)
    room.status = RoomStatus.HORS_SERVICE
    db.commit()
    assert waitlist_service.slot_freed(db, room, booking.start_at, booking.end_at) == 0


def test_refused_registrations(client, db, student, teacher, room, booking):
    def refusal(response):
        return response.status_code, response.json()["detail"]

    assert refusal(join(client, student, room, "14:00", "15:00")) == (409, waitlist_service.SLOT_FREE)
    assert refusal(join(client, teacher, room)) == (409, waitlist_service.OWN_BOOKING)
    join(client, student, room)
    assert refusal(join(client, student, room)) == (409, waitlist_service.ALREADY_WAITING)
    assert join(client, student, room, day=open_day(20)).status_code == 400
    make_blocking(db, room, open_day(DAY), time(16), time(18), reason="Examen")
    assert refusal(join(client, student, room, "16:00", "17:00")) == (
        409,
        booking_service.ROOM_BLOCKED.format(reason="Examen"),
    )
    amphi = make_room(db, code="AMPHI-A", room_type=RoomType.AMPHITHEATRE)
    assert refusal(join(client, student, amphi)) == (400, booking_service.AMPHITHEATRE)
    out = make_room(db, code="A-103", status=RoomStatus.HORS_SERVICE)
    assert join(client, student, out).status_code == 409


def test_someone_elses_entry_is_not_found(client, make_user, student, room, booking):
    entry = join(client, student, room).json()
    make_user(email="salma@usms.ac.ma")
    salma = auth_header(login(client, "salma@usms.ac.ma").json()["access_token"])
    assert client.delete(f"{URL}/{entry['id']}", headers=salma).status_code == 404


@pytest.mark.parametrize("role", [Role.GESTIONNAIRE, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_other_roles_get_403(client, make_user, role):
    assert client.get(f"{URL}/me", headers=headers_for(client, make_user, role)).status_code == 403
