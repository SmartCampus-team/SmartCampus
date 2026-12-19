"""Paramètres des règles de gestion, dans la table settings (SC-26, SC-59 : EF-ADMIN-01).

Le code lit la valeur en base à chaque contrôle, jamais une constante : une valeur changée par
l'administrateur s'applique à l'action suivante, sans redémarrer l'API (SC-59). Chaque modification
écrit l'ancienne et la nouvelle valeur dans AuditLog.
"""

import enum
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.setting import Setting
from src.models.user import User
from src.services import audit_service, campus_clock
from src.services.common import ServiceError

MISSING = "Paramètre « {key} » absent de la table settings : lancez « alembic upgrade head »."
UNKNOWN = "Paramètre inconnu : « {key} »."
NOT_AN_INTEGER = "« {label} » doit être un nombre entier."
NOT_POSITIVE = "« {label} » doit être supérieur à 0."
TOO_LARGE = "« {label} » ne peut pas dépasser {maximum} {unit}."
NOT_A_DATE = "« {label} » doit être une date AAAA-MM-JJ."
PAST_DATE = "« {label} » ne peut pas être une date passée."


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
    # Délai de check-in après le début, en minutes (RG-06) : lu par le check-in de SC-10
    CHECKIN_DELAY_MINUTES = "checkin_delay_minutes"
    # Délai d'alerte d'une demande en attente, en jours ouvrés (RG-17) : lu par SC-66
    REQUEST_ALERT_WORKING_DAYS = "request_alert_working_days"


class SettingKind(enum.StrEnum):
    INTEGER = "entier"
    DATE = "date"


@dataclass(frozen=True)
class Rule:
    """Une règle affichée sur l'écran « Paramètres » : libellé, unité, règle du cahier des charges."""

    key: SettingKey
    label: str
    group: str
    rule: str
    unit: str = ""
    kind: SettingKind = SettingKind.INTEGER
    maximum: int | None = None  # garde-fou contre une faute de frappe (ex. 3000 jours)


BOOKINGS = "Réservations des salles"
REQUESTS = "Demandes administratives"

# Dans l'ordre de l'écran
RULES = (
    Rule(
        SettingKey.HORIZON_DAYS_STUDENT,
        "Horizon de réservation d'un étudiant",
        BOOKINGS,
        "RG-04",
        "jours",
        maximum=365,
    ),
    Rule(
        SettingKey.HORIZON_DAYS_TEACHER,
        "Horizon de réservation d'un enseignant",
        BOOKINGS,
        "RG-04",
        "jours",
        maximum=365,
    ),
    Rule(SettingKey.SEMESTER_END_DATE, "Fin du semestre", BOOKINGS, "RG-04", kind=SettingKind.DATE),
    Rule(
        SettingKey.MAX_UPCOMING_BOOKINGS_STUDENT,
        "Réservations à venir d'un étudiant, au plus",
        BOOKINGS,
        "RG-07",
        "réservations",
        maximum=100,
    ),
    Rule(
        SettingKey.MAX_WEEKLY_HOURS_STUDENT,
        "Heures réservées par semaine par un étudiant, au plus",
        BOOKINGS,
        "RG-07",
        "heures",
        maximum=72,
    ),
    Rule(
        SettingKey.CANCELLATION_NOTICE_HOURS,
        "Délai d'annulation avant le début",
        BOOKINGS,
        "RG-05",
        "heures",
        maximum=168,
    ),
    Rule(
        SettingKey.CHECKIN_DELAY_MINUTES,
        "Délai de check-in après le début",
        BOOKINGS,
        "RG-06",
        "minutes",
        maximum=240,
    ),
    Rule(
        SettingKey.REQUEST_ALERT_WORKING_DAYS,
        "Délai d'alerte d'une demande en attente",
        REQUESTS,
        "RG-17",
        "jours ouvrés",
        maximum=60,
    ),
)
RULES_BY_KEY = {rule.key.value: rule for rule in RULES}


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


def list_settings(db: Session) -> list[tuple[Rule, Setting]]:
    """Chaque règle de l'écran avec sa ligne en base (SC-59) ; erreur 500 explicite si l'une manque."""
    stored = {setting.key: setting for setting in db.scalars(select(Setting))}
    missing = [rule.key.value for rule in RULES if rule.key.value not in stored]
    if missing:
        raise RuntimeError(MISSING.format(key=missing[0]))
    return [(rule, stored[rule.key.value]) for rule in RULES]


def normalize(rule: Rule, raw: str) -> str:
    """Valeur contrôlée et écrite comme en base (« 07 » → « 7 ») ; 422 avec la raison sinon."""
    text = raw.strip()
    if rule.kind == SettingKind.DATE:
        try:
            day = date.fromisoformat(text)
        except ValueError:
            raise ServiceError(422, NOT_A_DATE.format(label=rule.label)) from None
        if day < campus_clock.today():
            raise ServiceError(422, PAST_DATE.format(label=rule.label))
        return day.isoformat()
    try:
        number = int(text)
    except ValueError:
        raise ServiceError(422, NOT_AN_INTEGER.format(label=rule.label)) from None
    if number <= 0:
        raise ServiceError(422, NOT_POSITIVE.format(label=rule.label))
    if rule.maximum is not None and number > rule.maximum:
        raise ServiceError(422, TOO_LARGE.format(label=rule.label, maximum=rule.maximum, unit=rule.unit))
    return str(number)


def update(db: Session, admin: User, values: dict[str, str], ip: str | None = None) -> list[tuple[Rule, Setting]]:
    """Enregistre les nouvelles valeurs, toutes ou aucune ; une ligne AuditLog par valeur changée."""
    checked: dict[str, str] = {}
    for key, raw in values.items():
        rule = RULES_BY_KEY.get(key)
        if rule is None:
            raise ServiceError(422, UNKNOWN.format(key=key))
        checked[key] = normalize(rule, raw)
    for rule, setting in list_settings(db):
        new = checked.get(setting.key)
        if new is None or new == setting.value:
            continue
        target = f"{rule.label} ({setting.key}) : {setting.value} → {new}"
        setting.value = new
        audit_service.record(db, "SETTING_UPDATED", actor=admin, target=target, ip=ip)
    db.commit()
    return list_settings(db)
