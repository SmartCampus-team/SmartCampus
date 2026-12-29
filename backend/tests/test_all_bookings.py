from datetime import time

import pytest

from src.models.booking import BookingStatus
from src.models.user import Role
from src.services import booking_list_service
from tests.factories import headers_for, make_booking, make_room, open_day

URL = "/api/bookings"


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def bookings(db, make_user):
    teacher = make_user(email="amine@usms.ac.ma", role=Role.ENSEIGNANT)
    student = make_user(email="salma@usms.ac.ma")
    a101, b201 = make_room(db, code="A-101"), make_room(db, code="B-201", building="Bâtiment B")
    first, second = open_day(1), open_day(4)
    return {
        "late": make_booking(db, a101, teacher, second, time(10), time(12), purpose="Cours de réseaux"),
        "early": make_booking(db, b201, student, first, time(14), time(15), purpose="Révision"),
        "pending": make_booking(db, a101, teacher, first, time(8), time(9), status=BookingStatus.EN_ATTENTE),
        "cancelled": make_booking(db, a101, student, first, time(16), time(17), status=BookingStatus.ANNULEE),
    }


def ids(client, manager, **params):
    response = client.get(URL, params=params, headers=manager)
    assert response.status_code == 200
    return [item["id"] for item in response.json()["items"]]


def test_manager_sees_rooms_and_who_booked_them_in_date_order(client, manager, bookings):
    body = client.get(URL, headers=manager).json()
    assert body["total"] == 4
    assert [item["id"] for item in body["items"]] == [
        bookings[name].id for name in ("pending", "early", "cancelled", "late")
    ]
    early = body["items"][1]
    assert (early["room"]["code"], early["purpose"], early["start"]) == ("B-201", "Révision", "14:00:00")
    assert early["holder"] == {"full_name": "Étudiant Test", "email": "salma@usms.ac.ma", "role": "etudiant"}


def test_filters(client, manager, bookings):
    late_day = open_day(4).isoformat()
    assert ids(client, manager, date_from=late_day) == [bookings["late"].id]
    assert bookings["late"].id not in ids(client, manager, date_to=open_day(1).isoformat())
    assert ids(client, manager, room_id=bookings["early"].room_id) == [bookings["early"].id]
    assert ids(client, manager, holder="AMINE") == [bookings["pending"].id, bookings["late"].id]
    assert ids(client, manager, status=["confirmee", "en_attente"]) == [
        bookings[name].id for name in ("pending", "early", "late")
    ]


def test_pages(client, manager, bookings):
    first = client.get(URL, params={"page_size": 3}, headers=manager).json()
    assert (first["total"], len(first["items"])) == (4, 3)
    assert ids(client, manager, page_size=3, page=2) == [bookings["late"].id]


def test_inverted_period_is_refused(client, manager):
    response = client.get(URL, params={"date_from": "2026-12-10", "date_to": "2026-12-01"}, headers=manager)
    assert (response.status_code, response.json()["detail"]) == (422, booking_list_service.BAD_PERIOD)


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_other_roles_get_403(client, make_user, role):
    assert client.get(URL, headers=headers_for(client, make_user, role)).status_code == 403
