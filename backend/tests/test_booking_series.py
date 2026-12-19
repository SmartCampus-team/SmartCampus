"""Créer une réservation récurrente hebdomadaire (SC-52 : EF-BOOK-07, RG-01, RG-04)."""

from datetime import time, timedelta

import pytest
from sqlalchemy import select

from src.models.audit_log import AuditLog
from src.models.booking import Booking, BookingStatus
from src.models.notification import Notification
from src.models.room import RoomType
from src.models.setting import Setting
from src.models.user import Role
from src.services import campus_clock
from src.services.series_service import ALL_IN_CONFLICT, SERIES_CANCELLED, TOO_SHORT
from tests.factories import headers_for, make_blocking, make_booking, make_room, open_day
from tests.helpers import reload_user

URL = "/api/bookings/series"


@pytest.fixture
def room(db):
    return make_room(db, code="A-101", capacity=40)


@pytest.fixture
def teacher(client, make_user):
    return headers_for(client, make_user, Role.ENSEIGNANT)


@pytest.fixture
def holder(db, teacher):
    return reload_user(db, "enseignant@usms.ac.ma")


@pytest.fixture
def day():
    return open_day(2)


def series(room, day, weeks=3, start="10:00", end="12:00", **extra):
    body = {
        "room_id": room.id,
        "date": day.isoformat(),
        "start": start,
        "end": end,
        "until": (day + timedelta(days=7 * weeks)).isoformat(),
        "purpose": "Cours de réseaux",
        "participants": 30,
    }
    return {**body, **extra}


def test_preview_lists_each_week_with_its_conflicts(client, db, room, teacher, holder, day):
    other = reload_user(db, "enseignant@usms.ac.ma")
    make_booking(db, room, other, day + timedelta(days=7), time(11), time(12))
    make_blocking(db, room, day + timedelta(days=14), time(8), time(20), reason="Examen")
    body = client.post(f"{URL}/preview", json=series(room, day), headers=teacher).json()
    assert [item["date"] for item in body["occurrences"]] == [
        (day + timedelta(days=7 * week)).isoformat() for week in range(4)
    ]
    assert [item["available"] for item in body["occurrences"]] == [True, False, False, True]
    assert body["occurrences"][1]["problem"].startswith("Créneau déjà réservé")
    assert body["occurrences"][2]["problem"] == "Salle bloquée sur ce créneau : Examen."
    assert (body["free"], body["conflicts"], body["approval_reason"]) == (2, 2, None)
    assert db.scalars(select(Booking).where(Booking.series_id.is_not(None))).all() == []  # rien n'est créé


def test_conflicts_must_be_accepted(client, db, room, teacher, holder, day):
    make_booking(db, room, holder, day + timedelta(days=7), time(10), time(12))
    response = client.post(URL, json=series(room, day), headers=teacher)
    assert (response.status_code, response.json()["detail"]) == (
        409,
        "1 séance en conflit : créez la série sans elles ou choisissez un autre créneau.",
    )


def test_series_is_created_without_the_conflicts(client, db, room, teacher, holder, day):
    make_booking(db, room, holder, day + timedelta(days=7), time(10), time(12))
    response = client.post(URL, json=series(room, day, skip_conflicts=True), headers=teacher)
    assert response.status_code == 201
    body = response.json()
    assert len(body["created"]) == 3 and [item["date"] for item in body["skipped"]] == [
        (day + timedelta(days=7)).isoformat()
    ]
    assert {item["series_id"] for item in body["created"]} == {body["series_id"]}
    assert {item["status"] for item in body["created"]} == {"confirmee"}
    [line] = db.scalars(select(AuditLog).where(AuditLog.action == "BOOKING_SERIES_CREATED")).all()
    assert "3 réservations ; 1 séance(s) en conflit écartée(s)" in line.target
    [notification] = db.scalars(select(Notification).where(Notification.kind == "booking_series_created")).all()
    assert notification.title == "Série hebdomadaire enregistrée : salle A-101, 3 séances"
    assert "1 séance(s) en conflit n'ont pas été réservées." in notification.body


def test_series_goes_beyond_the_30_day_horizon_until_the_semester_end(client, room, teacher, day):
    response = client.post(URL, json=series(room, day, weeks=10), headers=teacher)
    assert response.status_code == 201
    assert len(response.json()["created"]) == 11
    last = response.json()["created"][-1]["date"]
    assert last == (day + timedelta(days=70)).isoformat()  # au-delà de l'horizon de 30 jours (RG-04)


def test_end_beyond_the_semester_is_refused(client, db, room, teacher, day):
    end = day + timedelta(days=14)
    db.get(Setting, "semester_end_date").value = end.isoformat()  # comme l'écran « Paramètres » (SC-59)
    db.commit()
    response = client.post(URL, json=series(room, day, weeks=3), headers=teacher)
    assert (response.status_code, response.json()["detail"]) == (
        400,
        f"La série ne peut pas dépasser la fin du semestre, le {end:%d/%m/%Y}.",
    )
    assert client.get(f"{URL}/semester", headers=teacher).json() == {"semester_end": end.isoformat()}


def test_end_must_be_a_week_later(client, room, teacher, day):
    body = series(room, day, until=(day + timedelta(days=6)).isoformat())
    response = client.post(f"{URL}/preview", json=body, headers=teacher)
    assert (response.status_code, response.json()["detail"]) == (400, TOO_SHORT)


def test_first_session_respects_the_horizon(client, room, teacher):
    far = campus_clock.next_open_day(campus_clock.today() + timedelta(days=35))
    response = client.post(f"{URL}/preview", json=series(room, far, weeks=2), headers=teacher)
    assert response.status_code == 400
    assert response.json()["detail"].startswith("Réservation trop lointaine")


def test_all_in_conflict(client, db, room, teacher, holder, day):
    for week in range(3):
        make_booking(db, room, holder, day + timedelta(days=7 * week), time(9), time(11))
    response = client.post(URL, json=series(room, day, weeks=2, skip_conflicts=True), headers=teacher)
    assert (response.status_code, response.json()["detail"]) == (409, ALL_IN_CONFLICT)


def test_amphitheatre_series_waits_for_validation(client, db, teacher, day):
    amphi = make_room(db, code="AMPHI-A", room_type=RoomType.AMPHITHEATRE, capacity=200)
    preview = client.post(f"{URL}/preview", json=series(amphi, day, weeks=1), headers=teacher).json()
    assert preview["approval_reason"] == "Amphithéâtre"
    created = client.post(URL, json=series(amphi, day, weeks=1), headers=teacher).json()["created"]
    assert {(item["status"], item["approval_reason"]) for item in created} == {("en_attente", "Amphithéâtre")}


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.GESTIONNAIRE])
def test_only_teachers_see_the_recurrence(client, make_user, room, day, role):
    headers = headers_for(client, make_user, role)
    assert client.get(f"{URL}/semester", headers=headers).status_code == 403
    assert client.post(f"{URL}/preview", json=series(room, day), headers=headers).status_code == 403
    assert client.post(URL, json=series(room, day), headers=headers).status_code == 403


def test_cancel_one_occurrence_or_the_whole_series(client, db, room, teacher, day):
    created = client.post(URL, json=series(room, day), headers=teacher).json()
    first, second = created["created"][0], created["created"][1]
    assert client.post(f"/api/bookings/{first['id']}/cancel", json={}, headers=teacher).status_code == 200
    upcoming = client.get("/api/bookings/me", headers=teacher).json()["upcoming"]
    assert len(upcoming) == 3 and {item["series_id"] for item in upcoming} == {created["series_id"]}

    response = client.post(f"{URL}/{created['series_id']}/cancel", headers=teacher)
    assert response.json() == {"cancelled": 3}
    db.expire_all()
    assert db.get(Booking, second["id"]).cancel_reason == SERIES_CANCELLED
    assert client.get("/api/bookings/me", headers=teacher).json()["upcoming"] == []
    assert db.scalar(select(AuditLog).where(AuditLog.action == "BOOKING_SERIES_CANCELLED")) is not None
    notification = db.scalar(select(Notification).where(Notification.kind == "booking_series_cancelled"))
    assert notification.title == "Série annulée : salle A-101, 3 séances"
    again = client.post(f"{URL}/{created['series_id']}/cancel", headers=teacher)
    assert again.json() == {"cancelled": 0}


def test_cannot_cancel_someone_elses_series(client, make_user, room, teacher, day):
    created = client.post(URL, json=series(room, day), headers=teacher).json()
    student = headers_for(client, make_user, Role.ETUDIANT)
    assert client.post(f"{URL}/{created['series_id']}/cancel", headers=student).status_code == 404
    assert client.post(f"{URL}/inconnue/cancel", headers=teacher).status_code == 404


def test_started_session_is_not_cancelled_with_the_series(client, db, room, teacher, holder, day):
    created = client.post(URL, json=series(room, day, weeks=1), headers=teacher).json()
    first = db.get(Booking, created["created"][0]["id"])
    first.start_at = campus_clock.now() - timedelta(minutes=30)
    first.end_at = campus_clock.now() + timedelta(minutes=30)
    db.commit()
    assert client.post(f"{URL}/{created['series_id']}/cancel", headers=teacher).json() == {"cancelled": 1}
    db.expire_all()
    assert db.get(Booking, first.id).status == BookingStatus.CONFIRMEE
