"""Lecture des paramètres des règles de gestion dans la table settings (SC-26)."""

import enum
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.setting import Setting

MISSING = "Paramètre « {key} » absent de la table settings : lancez « alembic upgrade head »."


class SettingKey(enum.StrEnum):
    # Horizon de réservation, en jours (RG-04)
    HORIZON_DAYS_STUDENT = "booking_horizon_days_student"
    HORIZON_DAYS_TEACHER = "booking_horizon_days_teacher"
    # Quotas d'un étudiant (RG-07)
    MAX_UPCOMING_BOOKINGS_STUDENT = "max_upcoming_bookings_student"
    MAX_WEEKLY_HOURS_STUDENT = "max_weekly_hours_student"
    # Délai d'annulation, en heures avant le début (RG-05, SC-29)
    CANCELLATION_NOTICE_HOURS = "cancellation_notice_hours"
    # Fin du semestre : dernière date d'une réservation récurrente (RG-04, SC-52)
    SEMESTER_END_DATE = "semester_end_date"


def get_value(db: Session, key: SettingKey) -> str:
    """Valeur d'un paramètre, en texte ; erreur 500 explicite s'il manque (base pas à jour)."""
    value = db.scalar(select(Setting.value).where(Setting.key == key))
    if value is None:
        raise RuntimeError(MISSING.format(key=key))
    return value


def get_int(db: Session, key: SettingKey) -> int:
    """Valeur entière d'un paramètre."""
    return int(get_value(db, key))


def get_date(db: Session, key: SettingKey) -> date:
    """Date d'un paramètre, écrite AAAA-MM-JJ (SC-52)."""
    return date.fromisoformat(get_value(db, key))
