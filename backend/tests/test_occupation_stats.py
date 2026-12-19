"""Tableau de bord d'occupation (SC-61 : EF-ADMIN-03, RG-06)."""

from datetime import time, timedelta

import pytest

from src.models.booking import BookingStatus
from src.models.room import RoomStatus, RoomType
from src.models.user import Role
from src.services import campus_clock, stats_service
from tests.factories import headers_for, make_booking, make_room
from tests.helpers import reload_user

URL = "/api/stats/occupation"
MONDAY = stats_service.monday(campus_clock.today())


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def holder(db, client, make_user):
    headers_for(client, make_user, Role.ENSEIGNANT)
    return reload_user(db, "enseignant@usms.ac.ma")


def day_of(week_offset, weekday=0):
    """Un jour ouvré : `weekday` (0 = lundi) de la semaine décalée de `week_offset` semaines."""
    return MONDAY + timedelta(weeks=week_offset, days=weekday)


def test_rate_is_booked_hours_over_72_hours_per_room_and_week(client, db, manager, holder):
    a101 = make_room(db, code="A-101", building="Bâtiment A")
    a102 = make_room(db, code="A-102", building="Bâtiment A")
    b201 = make_room(db, code="B-201", building="Bâtiment B", room_type=RoomType.SALLE_TP)
    make_booking(db, a101, holder, day_of(0), time(8), time(20))  # 12 h cette semaine
    make_booking(db, a101, holder, day_of(-1, 2), time(10), time(16), status=BookingStatus.TERMINEE)  # 6 h
    make_booking(db, b201, holder, day_of(-3, 5), time(8), time(14))  # 6 h, il y a 3 semaines
    # Ne comptent pas : annulée, en attente, refusée, et la semaine d'avant la période
    make_booking(db, a102, holder, day_of(0, 1), time(8), time(20), status=BookingStatus.ANNULEE)
    make_booking(db, a102, holder, day_of(0, 2), time(8), time(20), status=BookingStatus.EN_ATTENTE)
    make_booking(db, a102, holder, day_of(0, 3), time(8), time(20), status=BookingStatus.REFUSEE)
    make_booking(db, a102, holder, day_of(-4), time(8), time(20))

    body = client.get(URL, headers=manager).json()
    assert (body["period_start"], body["period_end"]) == (day_of(-3).isoformat(), day_of(0, 5).isoformat())
    assert (body["hours_per_room_week"], body["room_count"], body["available_hours"]) == (72, 3, 864)
    assert (body["booked_hours"], body["rate"]) == (24.0, round(24 / 864, 4))
    assert [(w["week_start"], w["booked_hours"]) for w in body["weeks"]] == [
        (day_of(-3).isoformat(), 6.0),
        (day_of(-2).isoformat(), 0.0),
        (day_of(-1).isoformat(), 6.0),
        (day_of(0).isoformat(), 12.0),
    ]
    assert body["weeks"][-1]["rate"] == round(12 / (72 * 3), 4)
    # Classement : la salle la plus demandée d'abord
    assert [(r["code"], r["booked_hours"], r["bookings"]) for r in body["rooms"]] == [
        ("A-101", 18.0, 2),
        ("B-201", 6.0, 1),
        ("A-102", 0.0, 0),
    ]
    assert body["rooms"][0]["weekly_rates"] == [0.0, 0.0, round(6 / 72, 4), round(12 / 72, 4)]
    assert body["rooms"][0]["rate"] == round(18 / 288, 4)
    assert [(b["building"], b["rooms"], b["booked_hours"]) for b in body["buildings"]] == [
        ("Bâtiment A", 2, 18.0),
        ("Bâtiment B", 1, 6.0),
    ]
    assert body["buildings"][0]["rate"] == round(18 / (72 * 4 * 2), 4)


def test_no_show_rate_waits_for_the_check_in(client, manager):
    assert client.get(URL, headers=manager).json()["no_show"] == {
        "available": False,
        "rate": None,
        "message": "Le check-in (SC-10) n'est pas encore livré : l'indicateur s'affichera ensuite.",
    }


def test_choose_the_weeks_and_the_building(client, db, manager, holder):
    a101 = make_room(db, code="A-101", building="Bâtiment A")
    b201 = make_room(db, code="B-201", building="Bâtiment B")
    make_booking(db, a101, holder, day_of(1, 3), time(9), time(11))
    make_booking(db, b201, holder, day_of(2), time(9), time(12))
    params = {"start": day_of(1, 4).isoformat(), "weeks": 2, "building": "Bâtiment B"}  # un vendredi
    body = client.get(URL, params=params, headers=manager).json()
    assert [w["week_start"] for w in body["weeks"]] == [day_of(1).isoformat(), day_of(2).isoformat()]
    assert [r["code"] for r in body["rooms"]] == ["B-201"] and body["booked_hours"] == 3.0
    assert (body["building"], body["building_options"]) == ("Bâtiment B", ["Bâtiment A", "Bâtiment B"])


def test_archived_rooms_are_left_out_and_out_of_service_rooms_count(client, db, manager):
    make_room(db, code="D-001", building="Bâtiment D", status=RoomStatus.ARCHIVEE)
    make_room(db, code="A-103", status=RoomStatus.HORS_SERVICE)
    body = client.get(URL, headers=manager).json()
    assert [r["code"] for r in body["rooms"]] == ["A-103"] and body["building_options"] == ["Bâtiment A"]


def test_no_room(client, manager):
    body = client.get(URL, params={"weeks": 1}, headers=manager).json()
    assert (body["room_count"], body["rate"], body["weeks"][0]["rate"], body["buildings"]) == (0, 0.0, 0.0, [])


@pytest.mark.parametrize("params", [{"weeks": 0}, {"weeks": 27}, {"building": "Bâtiment Z"}])
def test_bad_filters(client, db, manager, params):
    make_room(db)
    assert client.get(URL, params=params, headers=manager).status_code == 422


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_only_the_manager_sees_the_dashboard(client, make_user, role):
    assert client.get(URL, headers=headers_for(client, make_user, role)).status_code == 403
