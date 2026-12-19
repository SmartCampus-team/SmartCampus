"""Paramétrer les règles de gestion (SC-59 : EF-ADMIN-01, RG-03 à RG-07, RG-17)."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from src.models.audit_log import AuditLog
from src.models.setting import Setting
from src.models.user import Role
from src.services import campus_clock
from tests.factories import booking_body, headers_for, make_room, open_day

URL = "/api/settings"


@pytest.fixture
def admin(client, make_user):
    return headers_for(client, make_user, Role.ADMINISTRATEUR)


def test_lists_every_rule_with_its_value(client, admin):
    body = client.get(URL, headers=admin).json()
    assert [item["key"] for item in body] == [
        "booking_horizon_days_student",
        "booking_horizon_days_teacher",
        "semester_end_date",
        "max_upcoming_bookings_student",
        "max_weekly_hours_student",
        "cancellation_notice_hours",
        "checkin_delay_minutes",
        "request_alert_working_days",
    ]
    first = body[0]
    assert (first["label"], first["value"], first["unit"], first["rule"], first["kind"]) == (
        "Horizon de réservation d'un étudiant",
        "7",
        "jours",
        "RG-04",
        "entier",
    )
    assert body[-1]["group"] == "Demandes administratives" and body[2]["kind"] == "date"


def test_update_records_the_old_and_new_value(client, db, admin):
    values = {"max_upcoming_bookings_student": " 06 ", "cancellation_notice_hours": "2"}
    response = client.put(URL, json={"values": values}, headers=admin)
    assert response.status_code == 200
    values = {item["key"]: item["value"] for item in response.json()}
    assert (values["max_upcoming_bookings_student"], values["cancellation_notice_hours"]) == ("6", "2")
    # Une seule ligne : le délai d'annulation garde sa valeur (2 → 2)
    [line] = db.scalars(select(AuditLog).where(AuditLog.action == "SETTING_UPDATED")).all()
    assert line.target == "Réservations à venir d'un étudiant, au plus (max_upcoming_bookings_student) : 4 → 6"
    assert line.actor_email == "administrateur@usms.ac.ma"


def test_new_semester_end(client, db, admin):
    day = (campus_clock.today() + timedelta(days=200)).isoformat()
    response = client.put(URL, json={"values": {"semester_end_date": day}}, headers=admin)
    assert response.status_code == 200
    assert db.get(Setting, "semester_end_date").value == day


@pytest.mark.parametrize(
    ("key", "value", "detail"),
    [
        (
            "booking_horizon_days_student",
            "0",
            "« Horizon de réservation d'un étudiant » doit être supérieur à 0.",
        ),
        (
            "max_weekly_hours_student",
            "-3",
            "« Heures réservées par semaine par un étudiant, au plus » doit être supérieur à 0.",
        ),
        ("checkin_delay_minutes", "quinze", "« Délai de check-in après le début » doit être un nombre entier."),
        (
            "booking_horizon_days_teacher",
            "3000",
            "« Horizon de réservation d'un enseignant » ne peut pas dépasser 365 jours.",
        ),
        ("semester_end_date", "30/01/2027", "« Fin du semestre » doit être une date AAAA-MM-JJ."),
        ("semester_end_date", "2020-01-30", "« Fin du semestre » ne peut pas être une date passée."),
        ("opening_hour", "9", "Paramètre inconnu : « opening_hour »."),
    ],
)
def test_bad_values_are_refused_and_nothing_changes(client, db, admin, key, value, detail):
    body = {"values": {"max_upcoming_bookings_student": "5", key: value}}
    response = client.put(URL, json=body, headers=admin)
    assert (response.status_code, response.json()["detail"]) == (422, detail)
    db.expire_all()
    assert db.get(Setting, "max_upcoming_bookings_student").value == "4"  # tout ou rien
    assert db.scalar(select(AuditLog).where(AuditLog.action == "SETTING_UPDATED")) is None


def test_empty_update_is_refused(client, admin):
    assert client.put(URL, json={"values": {}}, headers=admin).status_code == 422


def test_new_value_applies_to_the_next_action_without_restart(client, db, make_user, admin):
    room = make_room(db)
    student = headers_for(client, make_user, Role.ETUDIANT)
    far = open_day(5)
    accepted = client.post("/api/bookings", json=booking_body(room, far, "10:00", "11:00"), headers=student)
    assert accepted.status_code == 201
    client.put(URL, json={"values": {"booking_horizon_days_student": "2"}}, headers=admin)
    refused = client.post("/api/bookings", json=booking_body(room, open_day(5), "14:00", "15:00"), headers=student)
    assert (refused.status_code, refused.json()["detail"].startswith("Réservation trop lointaine")) == (400, True)


@pytest.mark.parametrize("role", [Role.ETUDIANT, Role.ENSEIGNANT, Role.GESTIONNAIRE, Role.SCOLARITE])
def test_other_roles_get_403(client, make_user, role):
    headers = headers_for(client, make_user, role)
    assert client.get(URL, headers=headers).status_code == 403
    assert client.put(URL, json={"values": {"checkin_delay_minutes": "20"}}, headers=headers).status_code == 403


def test_missing_row_gives_a_clear_error(db):
    from src.services import setting_service

    db.delete(db.get(Setting, "checkin_delay_minutes"))
    db.commit()
    with pytest.raises(RuntimeError, match="checkin_delay_minutes"):
        setting_service.list_settings(db)
