from datetime import date, datetime, time, timedelta

import pytest

from src.models.admin_request import RequestStatus, RequestType
from src.models.user import Role
from src.services import campus_clock, late_request_service
from src.services.request_service import create_request
from tests.factories import headers_for, set_setting
from tests.helpers import reload_user

LIST, STATS = "/api/requests", "/api/stats/requests"
MONDAY = date(2026, 12, 14)


@pytest.fixture
def registrar(client, make_user):
    return headers_for(client, make_user, Role.SCOLARITE)


def deposit(db, days_ago, status=RequestStatus.EN_ATTENTE):
    request = create_request(db, reload_user(db), RequestType.ATTESTATION_SCOLARITE, "Demande de test")
    request.created_at = campus_clock.now() - timedelta(days=days_ago)
    request.status = status
    db.commit()
    return request.number


@pytest.fixture
def requests(db, make_user):
    make_user()
    return {
        "old": deposit(db, 10),
        "taken": deposit(db, 9, RequestStatus.EN_COURS),
        "new": deposit(db, 0),
    }


@pytest.mark.parametrize(
    ("today", "limit"),
    [
        (MONDAY + timedelta(days=4), MONDAY + timedelta(days=1)),
        (MONDAY + timedelta(days=5), MONDAY + timedelta(days=1)),
        (MONDAY + timedelta(days=6), MONDAY + timedelta(days=1)),
        (MONDAY + timedelta(days=7), MONDAY + timedelta(days=2)),
    ],
)
def test_saturday_and_sunday_are_not_working_days(today, limit):
    assert late_request_service.limit_day(today, 3) == limit


def test_late_after_more_than_three_working_days(db):
    friday = datetime.combine(MONDAY + timedelta(days=4), time(9), tzinfo=campus_clock.campus_tz())
    limit = late_request_service.late_before(db, friday)
    assert limit == campus_clock.at(MONDAY + timedelta(days=1), time(0))
    assert late_request_service.late_before(db, friday - timedelta(days=1)) == campus_clock.at(MONDAY, time(0))


def test_marker_in_the_lists_only_for_pending_requests(client, registrar, requests):
    items = client.get(LIST, headers=registrar).json()["items"]
    assert {item["number"]: item["late"] for item in items} == {
        requests["old"]: True,
        requests["taken"]: False,
        requests["new"]: False,
    }


def test_only_late_requests(client, registrar, requests):
    body = client.get(LIST, params={"late": True}, headers=registrar).json()
    assert (body["total"], body["items"][0]["number"]) == (1, requests["old"])


def test_marker_and_count_on_the_dashboard(client, registrar, requests):
    body = client.get(STATS, headers=registrar).json()
    assert (body["late"], body["late_days"]) == (1, 3)
    assert {item["number"] for item in body["recent"] if item["late"]} == {requests["old"]}
    assert client.get(STATS, params={"type": "releve_notes"}, headers=registrar).json()["late"] == 0


def test_the_delay_is_read_from_the_settings(client, db, registrar, requests):
    set_setting(db, "request_alert_working_days", 20)
    assert client.get(LIST, params={"late": True}, headers=registrar).json()["total"] == 0
    assert client.get(STATS, headers=registrar).json()["late_days"] == 20
