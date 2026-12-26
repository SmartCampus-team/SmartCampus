import csv
import io
from datetime import time, timedelta

import pytest

from src.models.booking import BookingStatus
from src.models.user import Role
from src.services import campus_clock, export_service
from src.services.stats_service import monday
from tests.factories import headers_for, make_booking, make_room, open_day


@pytest.fixture
def manager(client, make_user):
    return headers_for(client, make_user, Role.GESTIONNAIRE)


@pytest.fixture
def holder(make_user):
    return make_user(email="amine@usms.ac.ma", role=Role.ENSEIGNANT)


def read(response):
    assert response.status_code == 200
    assert response.content.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))


def test_bookings_filtered_by_period_and_room(client, db, manager, holder):
    a101, b201 = make_room(db, code="A-101"), make_room(db, code="B-201", building="Bâtiment B")
    day = open_day(1)
    make_booking(db, a101, holder, day, time(10), time(11, 30), purpose="Réseaux ; séance 1", participants=20)
    make_booking(db, b201, holder, day, time(10), time(12))
    make_booking(db, a101, holder, open_day(5), time(10), time(12), status=BookingStatus.ANNULEE)
    params = {"room_id": a101.id, "date_from": day.isoformat(), "date_to": day.isoformat()}
    response = client.get("/api/exports/bookings", params=params, headers=manager)
    header, row = read(response)
    assert header == list(export_service.BOOKING_HEADERS)
    assert row[1:] == [
        "A-101",
        "Bâtiment A",
        f"{day:%d/%m/%Y}",
        "10:00",
        "11:30",
        "1,5",
        "Étudiant Test",
        "amine@usms.ac.ma",
        "Enseignant",
        "Réseaux ; séance 1",
        "20",
        "Confirmée",
        "Non",
    ]
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert f'filename="reservations-{campus_clock.today():%Y-%m-%d}.csv"' in response.headers["content-disposition"]


def test_a_purpose_never_becomes_a_formula(client, db, manager, holder):
    make_booking(db, make_room(db), holder, open_day(1), time(10), time(12), purpose='=HYPERLINK("http://x")')
    _, row = read(client.get("/api/exports/bookings", headers=manager))
    assert row[10] == "'=HYPERLINK(\"http://x\")"


def test_dashboard_indicators(client, db, manager, holder):
    a101 = make_room(db, code="A-101")
    make_room(db, code="B-201", building="Bâtiment B")
    first = monday(campus_clock.today()) - timedelta(weeks=1)
    booking = make_booking(db, a101, holder, first, time(8), time(17))
    booking.checked_in_at = booking.start_at
    db.commit()
    make_booking(db, a101, holder, first, time(17), time(18), status=BookingStatus.NON_HONOREE)
    rows = read(client.get("/api/exports/occupation", params={"weeks": 2}, headers=manager))
    summary = dict(row for row in rows[1:7])
    assert summary["Heures réservées"] == "9"
    assert summary["Heures ouvrables"] == "288"
    assert summary["Taux d'occupation (%)"] == "3,12"
    assert summary["Taux de non-présentation (%)"] == "50"
    assert rows[8][:3] == ["Salle", "Bâtiment", "Type"]
    assert rows[8][6] == f"Semaine du {first:%d/%m/%Y} (%)"
    assert rows[9] == ["A-101", "Bâtiment A", "Salle de cours", "1", "9", "6,25", "12,5", "0"]


def test_dashboard_of_one_building_without_booking(client, db, manager):
    make_room(db, code="B-201", building="Bâtiment B")
    params = {"building": "Bâtiment B", "weeks": 1}
    rows = read(client.get("/api/exports/occupation", params=params, headers=manager))
    assert rows[2] == ["Bâtiment", "Bâtiment B"]
    assert rows[6] == ["Taux de non-présentation (%)", "Non disponible"]


def test_empty_cell():
    assert export_service.cell(None) == ""


@pytest.mark.parametrize("path", ["bookings", "occupation"])
@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.SCOLARITE, Role.ADMINISTRATEUR])
def test_other_roles_get_403(client, make_user, path, role):
    headers = headers_for(client, make_user, role)
    assert client.get(f"/api/exports/{path}", headers=headers).status_code == 403
