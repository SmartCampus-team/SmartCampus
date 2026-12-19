"""Incidents dans les salles (SC-55 : EF-INCID-01, SC-56 : EF-INCID-02, SC-57 : EF-INCID-03).

Étudiants et enseignants signalent un incident (multipart : salle, catégorie, description, photo
facultative) ; le gestionnaire des salles voit la liste de tous les incidents. Chaque auteur suit ses
propres signalements et lit les commentaires du gestionnaire (GET /api/incidents/me).
Seul le gestionnaire prend en charge, commente et clôture un incident (SC-57).
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.api.routes.requests import client_ip, content_disposition
from src.database import get_db
from src.models.incident import Incident, IncidentCategory, IncidentComment, IncidentStatus
from src.models.user import Role, User
from src.services import attachment_service, incident_service

router = APIRouter(prefix="/api/incidents", tags=["incidents"])

Reporter = Annotated[User, Depends(require_roles(Role.ETUDIANT, Role.ENSEIGNANT))]
Manager = Annotated[User, Depends(require_roles(Role.GESTIONNAIRE))]
Viewer = Annotated[User, Depends(require_roles(Role.ETUDIANT, Role.ENSEIGNANT, Role.GESTIONNAIRE))]
Db = Annotated[Session, Depends(get_db)]

Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]


class CommentOut(BaseModel):
    """Commentaire du gestionnaire, visible par l'auteur du signalement."""

    id: int
    author_name: str
    body: str
    created_at: datetime


def comment_out(comment: IncidentComment) -> CommentOut:
    return CommentOut(
        id=comment.id, author_name=comment.author.full_name, body=comment.body, created_at=comment.created_at
    )


class CommentIn(BaseModel):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]


class ResolveIn(BaseModel):
    # Dernier commentaire, facultatif : ce qui a été réparé
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None


class IncidentOut(BaseModel):
    id: int
    room_id: int
    room_code: str
    room_building: str
    category: IncidentCategory
    description: str
    status: IncidentStatus
    reporter_name: str
    has_photo: bool
    created_at: datetime
    updated_at: datetime
    comments: list[CommentOut]  # du plus ancien au plus récent (SC-56)
    assignee_name: str | None  # gestionnaire qui l'a pris en charge (SC-57)
    taken_at: datetime | None
    resolved_at: datetime | None


def incident_out(incident: Incident) -> IncidentOut:
    return IncidentOut(
        id=incident.id,
        room_id=incident.room_id,
        room_code=incident.room.code,
        room_building=incident.room.building,
        category=incident.category,
        description=incident.description,
        status=incident.status,
        reporter_name=incident.reporter.full_name,
        has_photo=incident.photo_size is not None,
        created_at=incident.created_at,
        updated_at=incident.updated_at,
        comments=[comment_out(comment) for comment in incident.comments],
        assignee_name=incident.assignee.full_name if incident.assignee else None,
        taken_at=incident.taken_at,
        resolved_at=incident.resolved_at,
    )


@router.post("", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def report_incident(
    reporter: Reporter,
    db: Db,
    http: Request,
    room_id: Annotated[int, Form()],
    category: Annotated[IncidentCategory, Form()],
    description: Annotated[Description, Form()],
    photo: UploadFile | None = None,
) -> IncidentOut:
    """Signalement (multipart) : l'incident naît « Ouvert ». Photo facultative (« photo ») : JPG ou PNG,
    5 Mo au plus ; 413 si elle est trop lourde, 415 pour un autre type réel.
    """
    content = photo.file.read(attachment_service.MAX_BYTES + 1) if photo and photo.filename else None
    filename = photo.filename if photo else None
    incident = incident_service.report(
        db, reporter, room_id, category, description, filename, content, ip=client_ip(http)
    )
    return incident_out(incident)


@router.get("", response_model=list[IncidentOut])
def list_incidents(manager: Manager, db: Db, status: IncidentStatus | None = Query(default=None)) -> list[IncidentOut]:
    """Tous les incidents, le plus récent d'abord ; « status » filtre la liste. Gestionnaire seulement."""
    return [incident_out(incident) for incident in incident_service.list_all(db, status)]


@router.get("/me", response_model=list[IncidentOut])
def my_incidents(reporter: Reporter, db: Db) -> list[IncidentOut]:
    """« Mes signalements » : les incidents de l'utilisateur connecté, le plus récent d'abord, avec les
    commentaires du gestionnaire. Jamais ceux des autres.
    """
    return [incident_out(incident) for incident in incident_service.list_mine(db, reporter)]


@router.get("/{incident_id}/photo")
def incident_photo(incident_id: int, user: Viewer, db: Db) -> Response:
    """La photo, servie seulement par l'API à l'auteur et au gestionnaire ; 404 pour tout autre compte."""
    incident = incident_service.get_photo(db, user, incident_id)
    return Response(
        content=incident.photo,
        media_type=incident.photo_content_type,
        headers={
            "Content-Disposition": content_disposition(incident.photo_filename or "photo"),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{incident_id}/take", response_model=IncidentOut)
def take_incident(incident_id: int, manager: Manager, db: Db, http: Request) -> IncidentOut:
    """Prise en charge : Ouvert → En cours. 409 depuis un autre statut. Gestionnaire seulement."""
    return incident_out(incident_service.take(db, manager, incident_id, ip=client_ip(http)))


@router.post("/{incident_id}/comments", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def comment_incident(incident_id: int, body: CommentIn, manager: Manager, db: Db) -> IncidentOut:
    """Commentaire visible par l'auteur du signalement ; 409 une fois l'incident résolu."""
    return incident_out(incident_service.add_comment(db, manager, incident_id, body.body))


@router.post("/{incident_id}/resolve", response_model=IncidentOut)
def resolve_incident(incident_id: int, body: ResolveIn, manager: Manager, db: Db, http: Request) -> IncidentOut:
    """Clôture : En cours → Résolu, avec un dernier commentaire facultatif. 409 depuis un autre statut."""
    comment = body.comment or None
    return incident_out(incident_service.resolve(db, manager, incident_id, comment, ip=client_ip(http)))
