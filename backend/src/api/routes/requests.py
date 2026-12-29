"""Demandes administratives"""

from datetime import date as Date
from datetime import datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.database import get_db
from src.models.admin_request import AdminRequest, RequestStatus, RequestType
from src.models.user import Role, User
from src.services import attachment_service, late_request_service, request_service, request_workflow
from src.services.request_service import RequestFilters

router = APIRouter(prefix="/api/requests", tags=["requests"])

Student = Annotated[User, Depends(require_roles(Role.ETUDIANT))]
Viewer = Annotated[User, Depends(require_roles(Role.ETUDIANT, Role.SCOLARITE))]
Registrar = Annotated[User, Depends(require_roles(Role.SCOLARITE))]
Db = Annotated[Session, Depends(get_db)]

Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]


class RequestCreate(BaseModel):
    request_type: RequestType
    description: Description = Field(examples=["Attestation pour la demande de bourse, en deux exemplaires."])


class RequestStudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    number: str
    request_type: RequestType
    description: str
    status: RequestStatus
    created_at: datetime
    updated_at: datetime
    student: RequestStudentOut
    agent: RequestStudentOut | None 
    response: str | None
    decided_at: datetime | None
    decided_by: RequestStudentOut | None


class RequestSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    number: str
    request_type: RequestType
    status: RequestStatus
    created_at: datetime
    updated_at: datetime


class RequestListItemOut(RequestSummaryOut):
    student: RequestStudentOut
    late: bool


def list_item(request: AdminRequest, late_before: datetime) -> RequestListItemOut:
    return RequestListItemOut(
        **RequestSummaryOut.model_validate(request).model_dump(),
        student=RequestStudentOut.model_validate(request.student),
        late=late_request_service.is_late(request, late_before),
    )


class RequestPageOut(BaseModel):
    items: list[RequestListItemOut]
    total: int
    page: int
    page_size: int


@router.get("", response_model=RequestPageOut)
def all_requests(
    _: Registrar,
    db: Db,
    q: Annotated[str | None, Query(max_length=120, description="Numéro ou e-mail de l'étudiant")] = None,
    request_status: Annotated[RequestStatus | None, Query(alias="status")] = None,
    request_type: Annotated[RequestType | None, Query(alias="type")] = None,
    date_from: Annotated[Date | None, Query(description="Déposée ce jour ou après")] = None,
    date_to: Annotated[Date | None, Query(description="Déposée ce jour ou avant")] = None,
    late: Annotated[bool, Query(description="Seulement les demandes en retard")] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> RequestPageOut:
   
    late_before = late_request_service.late_before(db)
    filters = RequestFilters(
        query=q,
        status=request_status,
        request_type=request_type,
        date_from=date_from,
        date_to=date_to,
        late_before=late_before if late else None,
    )
    result = request_service.list_all(db, filters, page, page_size)
    items = [list_item(item, late_before) for item in result.items]
    return RequestPageOut(items=items, total=result.total, page=page, page_size=page_size)


@router.get("/me", response_model=list[RequestSummaryOut])
def my_requests(
    student: Student,
    db: Db,
    q: Annotated[str | None, Query(max_length=20, description="Numéro ou partie du numéro")] = None,
    request_status: Annotated[RequestStatus | None, Query(alias="status")] = None,
    request_type: Annotated[RequestType | None, Query(alias="type")] = None,
) -> list[AdminRequest]:
    filters = RequestFilters(query=q, status=request_status, request_type=request_type)
    return request_service.list_mine(db, student, filters)


class RequestCountsOut(BaseModel):

    deposited: int
    en_attente: int
    en_cours: int
    infos_demandees: int  
    acceptee: int
    refusee: int
    terminee: int


class StudentSummaryOut(BaseModel):
    counts: RequestCountsOut
    latest: list[RequestSummaryOut] 


@router.get("/me/summary", response_model=StudentSummaryOut)
def my_summary(student: Student, db: Db) -> StudentSummaryOut:
    result = request_service.summary(db, student)
    by_status = {status.value: count for status, count in result.counts.items()}
    latest = [RequestSummaryOut.model_validate(item) for item in result.latest]
    return StudentSummaryOut(counts=RequestCountsOut(deposited=result.total, **by_status), latest=latest)


@router.post("", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def create_request(body: RequestCreate, student: Student, db: Db) -> AdminRequest:

    return request_service.create_request(db, student, body.request_type, body.description)


class HistoryAuthorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_name: str
    role: Role


class HistoryLineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: RequestStatus | None
    to_status: RequestStatus
    comment: str | None
    author: HistoryAuthorOut
    created_at: datetime

class AttachmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    filename: str
    content_type: str
    size: int  # octets
    created_at: datetime
    uploaded_by: HistoryAuthorOut

class RequestDetailOut(RequestOut):
    history: list[HistoryLineOut]  
    attachments: list[AttachmentOut]  


def detail_out(db: Session, request: AdminRequest) -> RequestDetailOut:
    history = [HistoryLineOut.model_validate(line) for line in request_service.list_history(db, request)]
    attachments = [AttachmentOut.model_validate(item) for item in attachment_service.list_for(db, request)]
    return RequestDetailOut(**RequestOut.model_validate(request).model_dump(), history=history, attachments=attachments)

@router.get("/agents", response_model=list[RequestStudentOut])
def request_agents(_: Registrar, db: Db) -> list[User]:
    return request_workflow.list_agents(db)

@router.get("/{request_id}", response_model=RequestDetailOut)
def get_request(request_id: int, user: Viewer, db: Db) -> RequestDetailOut:

    return detail_out(db, request_service.get_request(db, user, request_id))

@router.post("/{request_id}/take", response_model=RequestDetailOut)
def take_request(request_id: int, agent: Registrar, db: Db) -> RequestDetailOut:

    return detail_out(db, request_workflow.take(db, agent, request_id))

def client_ip(http: Request) -> str | None:
    return http.client.host if http.client else None


class DecisionIn(BaseModel):
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""

class ReassignIn(BaseModel):
    agent_id: int
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""

@router.post("/{request_id}/reassign", response_model=RequestDetailOut)
def reassign_request(request_id: int, body: ReassignIn, agent: Registrar, db: Db, http: Request) -> RequestDetailOut:
    request = request_workflow.reassign(db, agent, request_id, body.agent_id, body.comment, ip=client_ip(http))
    return detail_out(db, request)

@router.post("/{request_id}/accept", response_model=RequestDetailOut)
def accept_request(
    request_id: int, agent: Registrar, db: Db, http: Request, body: DecisionIn | None = None
) -> RequestDetailOut:
    comment = body.comment if body else None
    request = request_workflow.decide(db, agent, request_id, True, comment, ip=client_ip(http))
    return detail_out(db, request)

@router.post("/{request_id}/refuse", response_model=RequestDetailOut)
def refuse_request(request_id: int, body: DecisionIn, agent: Registrar, db: Db, http: Request) -> RequestDetailOut:
    request = request_workflow.decide(db, agent, request_id, False, body.comment, ip=client_ip(http))
    return detail_out(db, request)

@router.post("/{request_id}/ask-info", response_model=RequestDetailOut)
def ask_info(request_id: int, body: DecisionIn, agent: Registrar, db: Db) -> RequestDetailOut:
    return detail_out(db, request_workflow.ask_info(db, agent, request_id, body.comment))

@router.post("/{request_id}/attachments", response_model=RequestDetailOut, status_code=status.HTTP_201_CREATED)
def upload_attachment(request_id: int, file: UploadFile, student: Student, db: Db) -> RequestDetailOut:

    content = file.file.read(attachment_service.MAX_BYTES + 1)  # un octet de trop suffit pour refuser
    return detail_out(db, attachment_service.attach(db, student, request_id, file.filename, content))

def content_disposition(filename: str) -> str:
    fallback = "".join(char if char.isascii() and char not in '"\\' else "_" for char in filename)
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"

@router.get("/{request_id}/attachments/{attachment_id}")
def download_attachment(request_id: int, attachment_id: int, user: Viewer, db: Db) -> Response:
    attachment = attachment_service.get_file(db, user, request_id, attachment_id)
    return Response(
        content=attachment.content,
        media_type=attachment.content_type,
        headers={
            "Content-Disposition": content_disposition(attachment.filename),
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )

@router.post("/{request_id}/complete", response_model=RequestDetailOut)
def complete_request(
    request_id: int,
    student: Student,
    db: Db,
    message: Annotated[str, Form(max_length=2000)] = "",
    file: UploadFile | None = None,
) -> RequestDetailOut:

    content = file.file.read(attachment_service.MAX_BYTES + 1) if file else None
    filename = file.filename if file else None
    return detail_out(db, request_workflow.complete(db, student, request_id, message, filename, content))

@router.post("/{request_id}/close", response_model=RequestDetailOut)
def close_request(request_id: int, agent: Registrar, db: Db) -> RequestDetailOut:
    return detail_out(db, request_workflow.close(db, agent, request_id))
