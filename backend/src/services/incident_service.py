"""Incidents signalés dans une salle (SC-55 : EF-INCID-01).

Un étudiant ou un enseignant signale une panne : salle, catégorie, description et photo facultative.
L'incident naît « Ouvert » et le signalement écrit une ligne dans AuditLog. Le gestionnaire des salles
voit tous les incidents dans sa liste.

La photo est contrôlée comme une pièce de SC-44 (5 Mo au plus, type réel lu sur les premiers octets),
mais seuls JPG et PNG sont acceptés : c'est une photo. Elle n'est servie qu'à l'auteur du signalement et
au gestionnaire ; tout autre utilisateur reçoit 404, comme si elle n'existait pas.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from src.models.incident import Incident, IncidentCategory, IncidentStatus
from src.models.user import Role, User
from src.services import attachment_service, audit_service, room_service
from src.services.common import ServiceError

CATEGORY_LABELS = {
    IncidentCategory.AUDIOVISUEL: "Audiovisuel",
    IncidentCategory.INFORMATIQUE: "Informatique et réseau",
    IncidentCategory.ELECTRICITE: "Électricité et éclairage",
    IncidentCategory.CLIMATISATION: "Chauffage et climatisation",
    IncidentCategory.MOBILIER: "Mobilier",
    IncidentCategory.PROPRETE: "Propreté",
    IncidentCategory.AUTRE: "Autre",
}
STATUS_LABELS = {
    IncidentStatus.OUVERT: "Ouvert",
    IncidentStatus.EN_COURS: "En cours",
    IncidentStatus.RESOLU: "Résolu",
}
PHOTO_TYPES = ("image/jpeg", "image/png")

BAD_PHOTO = "« {name} » n'est pas une photo JPG ou PNG : seuls ces formats sont acceptés."
NOT_FOUND = "Incident introuvable."
NO_PHOTO = "Cet incident n'a pas de photo."


def label(incident: Incident) -> str:
    """« Incident n°12 : salle A-101, Audiovisuel », pour le journal d'audit et les messages."""
    return f"Incident n°{incident.id} : salle {incident.room.code}, {CATEGORY_LABELS[incident.category]}"


def check_photo(filename: str | None, content: bytes) -> tuple[str, str]:
    """Contrôle la photo comme une pièce de SC-44 ; renvoie son nom affiché et son type réel."""
    name = attachment_service.clean_filename(filename)
    if not content:
        raise ServiceError(422, attachment_service.EMPTY.format(name=name))
    if len(content) > attachment_service.MAX_BYTES:
        raise ServiceError(413, attachment_service.TOO_LARGE.format(name=name))
    media_type = attachment_service.real_type(content)
    if media_type not in PHOTO_TYPES:
        raise ServiceError(415, BAD_PHOTO.format(name=name))
    return name, media_type


def report(
    db: Session,
    reporter: User,
    room_id: int,
    category: IncidentCategory,
    description: str,
    filename: str | None = None,
    content: bytes | None = None,
    ip: str | None = None,
) -> Incident:
    """Crée l'incident au statut « Ouvert » ; 404 pour une salle inconnue ou archivée."""
    room = room_service.get_room(db, room_id)
    incident = Incident(room=room, reporter=reporter, category=category, description=description)
    if content is not None:
        incident.photo_filename, incident.photo_content_type = check_photo(filename, content)
        incident.photo_size = len(content)
        incident.photo = content
    db.add(incident)
    db.flush()
    audit_service.record(db, "INCIDENT_REPORTED", actor=reporter, target=label(incident), ip=ip)
    db.commit()
    return incident


def list_all(db: Session, status: IncidentStatus | None = None) -> list[Incident]:
    """Tous les incidents, pour le gestionnaire : le plus récent d'abord, filtrés par statut au besoin."""
    query = select(Incident).options(selectinload(Incident.room), selectinload(Incident.reporter))
    if status is not None:
        query = query.where(Incident.status == status)
    return list(db.scalars(query.order_by(Incident.created_at.desc(), Incident.id.desc())))


def get_photo(db: Session, user: User, incident_id: int) -> Incident:
    """La photo, pour l'auteur du signalement ou le gestionnaire ; 404 sinon, ou sans photo."""
    incident = db.get(Incident, incident_id)
    if incident is None or (user.role != Role.GESTIONNAIRE and incident.reporter_id != user.id):
        raise ServiceError(404, NOT_FOUND)
    if incident.photo_size is None:
        raise ServiceError(404, NO_PHOTO)
    return incident
