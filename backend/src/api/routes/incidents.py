from datetime import date as Date
from datetime import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, Form, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy.orm import Session
from src.api.deps import require_roles
from src.api.routes.requests import client_ip, content_disposition
from src.database import get_db
from src.models.incident import Incident, IncidentCategory, IncidentComment, IncidentStatus
from src.models.room import RoomStatus
from src.models.user import Role, User
from src.services import attachment_service, incident_history_service, incident_service
from src.services.incident_history_service import IncidentFilters

router = APIRouter(prefix="/api/incidents", tags=["incidents"])

Reporter = Annotated[User, Depends(require_roles(Role.ETUDIANT, Role.ENSEIGNANT))]
Manager = Annotated[User, Depends(require_roles(Role.GESTIONNAIRE))]
Viewer = Annotated[User, Depends(require_roles(Role.ETUDIANT, Role.ENSEIGNANT, Role.GESTIONNAIRE))]
Db = Annotated[Session, Depends(get_db)]

Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)]

class CommentOut(BaseModel):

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
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None

class CloseRoomIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=200)]

class IncidentOut(BaseModel):
    id: int
    room_id: int
    room_code: str
    room_building: str
    room_status: RoomStatus
    category: IncidentCategory
    description: str
    status: IncidentStatus
    reporter_name: str
    has_photo: bool
    created_at: datetime
    updated_at: datetime
    comments: list[CommentOut]  
    assignee_name: str | None 
    taken_at: datetime | None
    resolved_at: datetime | None

def incident_out(incident: Incident) -> IncidentOut:
    return IncidentOut(
        id=incident.id,
        room_id=incident.room_id,
        room_code=incident.room.code,
        room_building=incident.room.building,
        room_status=incident.room.status,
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
    
    content = photo.file.read(attachment_service.MAX_BYTES + 1) if photo and photo.filename else None
    filename = photo.filename if photo else None
    incident = incident_service.report(
        db, reporter, room_id, category, description, filename, content, ip=client_ip(http)
    )
    return incident_out(incident)

@router.get("", response_model=list[IncidentOut])
def list_incidents(manager: Manager, db: Db, status: IncidentStatus | None = Query(default=None)) -> list[IncidentOut]:
    return [incident_out(incident) for incident in incident_service.list_all(db, status)]

class RoomIncidentsOut(BaseModel):
    room_id: int
    code: str
    building: str
    total: int
    unresolved: int

class IncidentHistoryOut(BaseModel):
    items: list[IncidentOut]
    total: int
    page: int
    page_size: int
    rooms: list[RoomIncidentsOut]

@router.get("/search", response_model=IncidentHistoryOut)
def incident_history(
    _: Manager,
    db: Db,
    room_id: int | None = None,
    category: IncidentCategory | None = None,
    incident_status: Annotated[IncidentStatus | None, Query(alias="status")] = None,
    date_from: Annotated[Date | None, Query(description="Signalés ce jour ou après")] = None,
    date_to: Annotated[Date | None, Query(description="Signalés ce jour ou avant")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> IncidentHistoryOut:
    filters = IncidentFilters(
        room_id=room_id, category=category, status=incident_status, date_from=date_from, date_to=date_to
    )
    result = incident_history_service.search(db, filters, page, page_size)
    return IncidentHistoryOut(
        items=[incident_out(incident) for incident in result.items],
        total=result.total,
        page=page,
        page_size=page_size,
        rooms=[
            RoomIncidentsOut(
                room_id=item.room.id,
                code=item.room.code,
                building=item.room.building,
                total=item.total,
                unresolved=item.unresolved,
            )
            for item in result.rooms
        ],
    )

@router.get("/me", response_model=list[IncidentOut])
def my_incidents(reporter: Reporter, db: Db) -> list[IncidentOut]:

    return [incident_out(incident) for incident in incident_service.list_mine(db, reporter)]

@router.get("/{incident_id}/photo")
def incident_photo(incident_id: int, user: Viewer, db: Db) -> Response:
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
    return incident_out(incident_service.take(db, manager, incident_id, ip=client_ip(http)))

@router.post("/{incident_id}/comments", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def comment_incident(incident_id: int, body: CommentIn, manager: Manager, db: Db) -> IncidentOut:
    return incident_out(incident_service.add_comment(db, manager, incident_id, body.body))

@router.post("/{incident_id}/out-of-service", response_model=IncidentOut)
def close_incident_room(
    incident_id: int, body: CloseRoomIn, manager: Manager, db: Db, http: Request
) -> IncidentOut:
    return incident_out(incident_service.close_room(db, manager, incident_id, body.reason, ip=client_ip(http)))

@router.post("/{incident_id}/resolve", response_model=IncidentOut)
def resolve_incident(incident_id: int, body: ResolveIn, manager: Manager, db: Db, http: Request) -> IncidentOut:
    comment = body.comment or None
    return incident_out(incident_service.resolve(db, manager, incident_id, comment, ip=client_ip(http)))
