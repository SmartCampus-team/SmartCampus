import threading
from datetime import time

import pytest

from src.models.booking import BookingStatus
from src.models.room import RoomType
from src.models.user import Role
from src.services import booking_service
from tests.factories import booking_body, headers_for, make_blocking, make_booking, make_room, open_day
from tests.helpers import auth_header, login, reload_user

URL = "/api/bookings/conflict"


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def colleague(make_user):
    return make_user(email="collegue@usms.ac.ma", role=Role.ENSEIGNANT)


@pytest.fixture
def room(db):
    return make_room(db, code="A-101")


def ask(client, headers, room, start="10:00", end="12:00", **params):
    query = {"room_id": room.id, "date": open_day(2).isoformat(), "start": start, "end": end, **params}
    return client.get(URL, params=query, headers=headers)


def test_second_teacher_is_refused_then_sees_who_holds_the_room(client, db, teacher, colleague, room):
    make_booking(db, room, colleague, open_day(2), time(10), time(12))
    refused = client.post("/api/bookings", json=booking_body(room, open_day(2), "11:00", "12:00"), headers=teacher)
    assert (refused.status_code, refused.json()["detail"]) == (409, booking_service.SLOT_TAKEN)

    body = ask(client, teacher, room, "11:00", "12:00").json()
    assert body["conflict"] is True
    [slot] = body["occupied"]
    assert (slot["kind"], slot["start"], slot["end"], slot["mine"]) == ("reservation", "10:00:00", "12:00:00", False)
    assert slot["holder"]["email"] == "collegue@usms.ac.ma"


def test_two_teachers_at_the_same_time_only_one_gets_the_room(client, teacher, colleague, room):
    other = auth_header(login(client, "collegue@usms.ac.ma").json()["access_token"])
    codes: list[int] = []
    barrier = threading.Barrier(2)

    def book(headers):
        barrier.wait()
        body = booking_body(room, open_day(2), "10:00", "12:00")
        codes.append(client.post("/api/bookings", json=body, headers=headers).status_code)

    threads = [threading.Thread(target=book, args=(headers,)) for headers in (teacher, other)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == [201, 409]


def test_student_names_stay_private_and_students_see_no_name(client, db, teacher, colleague, make_user, room):
    student = headers_for(client, make_user, Role.ETUDIANT)
    make_booking(db, room, reload_user(db), open_day(2), time(10), time(11))
    assert ask(client, teacher, room, "10:00", "11:00").json()["occupied"][0]["holder"] is None
    make_booking(db, room, colleague, open_day(2), time(14), time(16))
    assert ask(client, student, room, "14:00", "15:00").json()["occupied"][0]["holder"] is None


def test_free_rooms_are_big_enough_same_type_and_building_first(client, db, teacher, colleague, room):
    make_booking(db, room, colleague, open_day(2), time(10), time(12))
    make_room(db, code="A-102", capacity=35)
    make_room(db, code="B-201", building="Bâtiment B", capacity=30)
    make_room(db, code="B-301", building="Bâtiment B", room_type=RoomType.SALLE_TP, capacity=28)
    make_room(db, code="C-001", capacity=8)
    make_room(db, code="AMPHI-A", room_type=RoomType.AMPHITHEATRE, capacity=200)
    busy = make_room(db, code="A-103")
    make_booking(db, busy, colleague, open_day(2), time(11), time(13))
    rooms = ask(client, teacher, room, participants=25).json()["rooms"]
    assert [item["code"] for item in rooms] == ["A-102", "B-201", "B-301"]


def test_amphitheatres_are_proposed_for_an_amphitheatre(client, db, teacher, colleague):
    amphi = make_room(db, code="AMPHI-A", room_type=RoomType.AMPHITHEATRE, capacity=200)
    make_room(db, code="AMPHI-B", room_type=RoomType.AMPHITHEATRE, capacity=150)
    make_booking(db, amphi, colleague, open_day(2), time(10), time(12), status=BookingStatus.EN_ATTENTE)
    body = ask(client, teacher, amphi, participants=100).json()
    assert [item["code"] for item in body["rooms"]] == ["AMPHI-B"]
    assert body["occupied"][0]["status"] == "en_attente"


def test_closest_free_slots_of_the_same_length(client, db, teacher, colleague, room):
    make_booking(db, room, colleague, open_day(2), time(10), time(12))
    make_blocking(db, room, open_day(2), time(14), time(20))
    slots = [(item["start"][:5], item["end"][:5]) for item in ask(client, teacher, room).json()["slots"]]
    assert slots == [("08:00", "10:00"), ("12:00", "14:00")]


def test_blocking_is_explained(client, db, teacher, room):
    make_blocking(db, room, open_day(2), time(8), time(20), reason="Maintenance")
    body = ask(client, teacher, room).json()
    assert (body["occupied"][0]["kind"], body["occupied"][0]["reason"], body["slots"]) == ("blocage", "Maintenance", [])


def test_no_conflict_and_own_booking_being_edited(client, db, teacher, room):
    assert ask(client, teacher, room).json() == {"conflict": False, "occupied": [], "rooms": [], "slots": []}
    mine = make_booking(db, room, reload_user(db, "enseignant@usms.ac.ma"), open_day(2), time(10), time(12))
    assert ask(client, teacher, room).json()["occupied"][0]["mine"] is True
    assert ask(client, teacher, room, exclude=mine.id).json()["conflict"] is False


def test_exclude_does_not_hide_someone_elses_booking(client, db, teacher, colleague, room):
    other = make_booking(db, room, colleague, open_day(2), time(10), time(12))
    assert ask(client, teacher, room, exclude=other.id).json()["conflict"] is True


@pytest.mark.parametrize("role", [Role.GESTIONNAIRE, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_only_students_and_teachers(client, make_user, room, role):
    assert ask(client, headers_for(client, make_user, role), room).status_code == 403
