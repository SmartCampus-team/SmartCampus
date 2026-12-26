from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from src.models.incident import Incident, IncidentCategory, IncidentComment, IncidentStatus
from src.models.user import Role, User
from src.services import (
    attachment_service,
    audit_service,
    campus_clock,
    notification_service,
    room_admin_service,
    room_service,
)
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
NOT_OPEN = "Seul un incident « Ouvert » se prend en charge : celui-ci est « {status} »."
NOT_TAKEN = "Prenez d'abord l'incident en charge : il est encore « Ouvert »."
ALREADY_RESOLVED = "L'incident est déjà « Résolu »."
CLOSED = "L'incident est « Résolu » : il ne se commente plus."
ROOM_CLOSED = "Salle {code} mise hors service : {reason}. {count} réservation{plural} annulée{plural}."
RESOLVED_ROOM = "L'incident est « Résolu » : il ne justifie plus de mettre la salle hors service."
MY_INCIDENTS = "/incidents"  


def label(incident: Incident) -> str:
    return f"Incident n°{incident.id} : salle {incident.room.code}, {CATEGORY_LABELS[incident.category]}"


def check_photo(filename: str | None, content: bytes) -> tuple[str, str]:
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


def _listing():
    return (
        select(Incident)
        .options(
            selectinload(Incident.room),
            selectinload(Incident.reporter),
            selectinload(Incident.assignee),
            selectinload(Incident.comments).selectinload(IncidentComment.author),
        )
        .order_by(Incident.created_at.desc(), Incident.id.desc())
    )


def list_all(db: Session, status: IncidentStatus | None = None) -> list[Incident]:
    query = _listing()
    if status is not None:
        query = query.where(Incident.status == status)
    return list(db.scalars(query))


def list_mine(db: Session, reporter: User) -> list[Incident]:
    return list(db.scalars(_listing().where(Incident.reporter_id == reporter.id)))


def get_photo(db: Session, user: User, incident_id: int) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None or (user.role != Role.GESTIONNAIRE and incident.reporter_id != user.id):
        raise ServiceError(404, NOT_FOUND)
    if incident.photo_size is None:
        raise ServiceError(404, NO_PHOTO)
    return incident


def lock(db: Session, incident_id: int) -> Incident:
    incident = db.get(Incident, incident_id, with_for_update=True)
    if incident is None:
        raise ServiceError(404, NOT_FOUND)
    return incident


def notify_reporter(db: Session, incident: Incident, title: str, body: str) -> None:
    notification_service.notify(db, incident.reporter, "incident_update", title, body, MY_INCIDENTS)


def touch(incident: Incident) -> None:
    incident.updated_at = campus_clock.now()


def take(db: Session, manager: User, incident_id: int, ip: str | None = None) -> Incident:
    incident = lock(db, incident_id)
    if incident.status != IncidentStatus.OUVERT:
        raise ServiceError(409, NOT_OPEN.format(status=STATUS_LABELS[incident.status]))
    incident.status = IncidentStatus.EN_COURS
    incident.assignee = manager
    incident.taken_at = campus_clock.now()
    touch(incident)
    audit_service.record(db, "INCIDENT_TAKEN", actor=manager, target=label(incident), ip=ip)
    notify_reporter(
        db,
        incident,
        f"Incident n°{incident.id} pris en charge",
        f"Votre signalement sur la salle {incident.room.code} ({CATEGORY_LABELS[incident.category]}) "
        f"passe « En cours » : {manager.full_name} s'en occupe.",
    )
    db.commit()
    return incident


def add_comment(db: Session, manager: User, incident_id: int, body: str) -> Incident:
    incident = lock(db, incident_id)
    if incident.status == IncidentStatus.RESOLU:
        raise ServiceError(409, CLOSED)
    incident.comments.append(IncidentComment(author=manager, body=body))
    touch(incident)
    notify_reporter(
        db,
        incident,
        f"Incident n°{incident.id} : nouveau commentaire",
        f"{manager.full_name} a commenté votre signalement sur la salle {incident.room.code} :\n« {body} »",
    )
    db.commit()
    return incident


def close_room(db: Session, manager: User, incident_id: int, reason: str, ip: str | None = None) -> Incident:
    incident = lock(db, incident_id)
    if incident.status == IncidentStatus.RESOLU:
        raise ServiceError(409, RESOLVED_ROOM)
    result = room_admin_service.close_room(db, incident.room_id, reason, manager, ip)
    count = len(result.cancelled)
    body = ROOM_CLOSED.format(
        code=result.room.code, reason=result.room.status_reason, count=count, plural="s" if count > 1 else ""
    )
    incident.comments.append(IncidentComment(author=manager, body=body))
    touch(incident)
    audit_service.record(db, "INCIDENT_ROOM_CLOSED", actor=manager, target=label(incident), ip=ip)
    notify_reporter(db, incident, f"Incident n°{incident.id} : salle {incident.room.code} hors service", body)
    db.commit()
    return incident


def resolve(
    db: Session, manager: User, incident_id: int, comment: str | None = None, ip: str | None = None
) -> Incident:
    incident = lock(db, incident_id)
    if incident.status == IncidentStatus.OUVERT:
        raise ServiceError(409, NOT_TAKEN)
    if incident.status == IncidentStatus.RESOLU:
        raise ServiceError(409, ALREADY_RESOLVED)
    if comment:
        incident.comments.append(IncidentComment(author=manager, body=comment))
    incident.status = IncidentStatus.RESOLU
    incident.resolved_at = campus_clock.now()
    touch(incident)
    audit_service.record(db, "INCIDENT_RESOLVED", actor=manager, target=label(incident), ip=ip)
    body = f"Votre signalement sur la salle {incident.room.code} ({CATEGORY_LABELS[incident.category]}) est résolu."
    notify_reporter(
        db,
        incident,
        f"Incident n°{incident.id} résolu",
        f"{body}\nCommentaire : « {comment} »" if comment else body,
    )
    db.commit()
    return incident
