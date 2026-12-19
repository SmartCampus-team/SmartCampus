"""Journal des actions sensibles, table audit_log (SC-14, ENF-14).

Chaque action sensible y écrit une ligne : connexions et échecs, comptes, salles, réservations,
demandes, incidents, paramètres. SC-60 (EF-ADMIN-02) : l'administrateur consulte et filtre ces lignes ;
aucune route ne les modifie ni ne les supprime.
"""

from dataclasses import dataclass
from datetime import date, time, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from src.models.audit_log import AuditLog
from src.models.user import User
from src.services import campus_clock
from src.services.common import ServiceError


def record(
    db: Session,
    action: str,
    *,
    actor: User | None = None,
    actor_email: str | None = None,
    target: str | None = None,
    ip: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else actor_email,
        action=action,
        target=target,
        ip_address=ip,
    )
    db.add(entry)
    return entry


# Libellés de l'écran « Historique » (SC-60) ; une action absente garde son nom technique
ACTION_LABELS = {
    "LOGIN_SUCCESS": "Connexion",
    "LOGIN_FAILED": "Échec de connexion",
    "ACCOUNT_LOCKED": "Compte bloqué",
    "LOGOUT": "Déconnexion",
    "PASSWORD_RESET_REQUESTED": "Demande de réinitialisation du mot de passe",
    "PASSWORD_RESET": "Mot de passe réinitialisé",
    "PROFILE_UPDATED": "Profil modifié",
    "PROFILE_PHOTO_UPDATED": "Photo de profil changée",
    "PROFILE_PHOTO_DELETED": "Photo de profil supprimée",
    "USER_CREATED": "Compte créé",
    "USER_UPDATED": "Compte modifié",
    "USER_ROLE_CHANGED": "Rôle changé",
    "USER_DEACTIVATED": "Compte désactivé",
    "USER_REACTIVATED": "Compte réactivé",
    "ROOM_CREATED": "Salle créée",
    "ROOM_UPDATED": "Salle modifiée",
    "ROOM_ARCHIVED": "Salle archivée",
    "ROOM_EQUIPMENT_UPDATED": "Équipements d'une salle modifiés",
    "ROOM_OUT_OF_SERVICE": "Salle mise hors service",
    "ROOM_BACK_IN_SERVICE": "Salle remise en service",
    "EQUIPMENT_CREATED": "Équipement créé",
    "EQUIPMENT_UPDATED": "Équipement modifié",
    "BLOCKING_CREATED": "Salle bloquée",
    "BLOCKING_REMOVED": "Blocage retiré",
    "BOOKING_CREATED": "Réservation créée",
    "BOOKING_UPDATED": "Réservation modifiée",
    "BOOKING_CANCELLED": "Réservation annulée",
    "BOOKING_APPROVED": "Demande de réservation validée",
    "BOOKING_REJECTED": "Demande de réservation refusée",
    "BOOKING_AUTO_REJECTED": "Demande de réservation refusée automatiquement",
    "BOOKING_SERIES_CREATED": "Série hebdomadaire créée",
    "BOOKING_SERIES_CANCELLED": "Série hebdomadaire annulée",
    "REQUEST_ACCEPTED": "Demande administrative acceptée",
    "REQUEST_REFUSED": "Demande administrative refusée",
    "INCIDENT_REPORTED": "Incident signalé",
    "INCIDENT_TAKEN": "Incident pris en charge",
    "INCIDENT_RESOLVED": "Incident résolu",
    "SETTING_UPDATED": "Paramètre modifié",
}

BAD_PERIOD = "La date de début de la période doit précéder sa date de fin."


@dataclass
class AuditFilters:
    actor: str | None = None  # partie de l'e-mail ou du nom de l'acteur
    action: str | None = None
    date_from: date | None = None  # jours du campus, bornes comprises
    date_to: date | None = None


@dataclass
class AuditPage:
    items: list[AuditLog]
    total: int


def label(action: str) -> str:
    return ACTION_LABELS.get(action, action)


def search(db: Session, filters: AuditFilters, page: int, page_size: int) -> AuditPage:
    """Lignes d'AuditLog, de la plus récente à la plus ancienne, filtrées par acteur, action et période
    (SC-60 : EF-ADMIN-02, ENF-14). Lecture seule : aucun service ne modifie ni ne supprime une ligne.
    """
    if filters.date_from and filters.date_to and filters.date_from > filters.date_to:
        raise ServiceError(422, BAD_PERIOD)
    statement = (
        select(AuditLog).outerjoin(User, User.id == AuditLog.actor_id).options(selectinload(AuditLog.actor))
    )
    if filters.actor and filters.actor.strip():
        pattern = f"%{filters.actor.strip()}%"
        statement = statement.where(or_(AuditLog.actor_email.ilike(pattern), User.full_name.ilike(pattern)))
    if filters.action:
        statement = statement.where(AuditLog.action == filters.action)
    if filters.date_from:
        statement = statement.where(AuditLog.created_at >= campus_clock.at(filters.date_from, time(0)))
    if filters.date_to:
        end = campus_clock.at(filters.date_to + timedelta(days=1), time(0))
        statement = statement.where(AuditLog.created_at < end)
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    newest_first = statement.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    items = db.scalars(newest_first.offset((page - 1) * page_size).limit(page_size))
    return AuditPage(items=list(items), total=total)


def actions(db: Session) -> list[str]:
    """Types d'action du filtre : ceux de l'application et ceux déjà écrits, par libellé."""
    written = set(db.scalars(select(AuditLog.action).distinct()))
    return sorted(set(ACTION_LABELS) | written, key=lambda action: label(action).lower())
