"""Demandes administratives : dépôt (SC-34 : EF-REQ-01, EF-REQ-02, RG-13), « Mes demandes »
(SC-35 : EF-REQ-04, RG-14), détail (SC-36 : EF-REQ-05, RG-14), liste de la scolarité (SC-37 : EF-REQ-08)
et traitement par la scolarité (SC-38 : EF-REQ-09, RG-13), avec l'historique des statuts (SC-39 : EF-REQ-13),
décision : acceptation ou refus motivé (SC-40 : EF-REQ-11, RG-15, ENF-18), demande de compléments
(SC-41 : EF-REQ-10, RG-15), pièces justificatives (SC-44 : EF-REQ-03, RG-16, ENF-17) et complément
de l'étudiant (SC-42 : EF-REQ-06, RG-16) et clôture (SC-43 : EF-REQ-12, ENF-18).
Accueil de l'étudiant : ses demandes par statut et les dernières (SC-62 : EF-REQ-07).

Aucune route ne modifie ni ne supprime une ligne d'historique."""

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
from src.services import attachment_service, request_service, request_workflow
from src.services.request_service import RequestFilters

router = APIRouter(prefix="/api/requests", tags=["requests"])

Student = Annotated[User, Depends(require_roles(Role.ETUDIANT))]
# Le détail : l'étudiant pour ses demandes, l'agent de scolarité pour toutes (SC-36)
Viewer = Annotated[User, Depends(require_roles(Role.ETUDIANT, Role.SCOLARITE))]
# Toutes les demandes : l'agent de scolarité seulement (SC-37, ENF-03)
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
    """Une demande : numéro, type, description, statut, dates de dépôt et de mise à jour."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    number: str
    request_type: RequestType
    description: str
    status: RequestStatus
    created_at: datetime
    updated_at: datetime
    student: RequestStudentOut
    agent: RequestStudentOut | None  # agent responsable, depuis la prise en charge (SC-38)
    # Décision (SC-40) : réponse visible par l'étudiant, date et agent
    response: str | None
    decided_at: datetime | None
    decided_by: RequestStudentOut | None


class RequestSummaryOut(BaseModel):
    """Une ligne de liste : numéro, type, statut, dates de dépôt et de dernière mise à jour."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    number: str
    request_type: RequestType
    status: RequestStatus
    created_at: datetime
    updated_at: datetime


class RequestListItemOut(RequestSummaryOut):
    student: RequestStudentOut


class RequestPageOut(BaseModel):
    """Une page de « Toutes les demandes » ; total = toutes pages confondues."""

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
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> RequestPageOut:
    """Toutes les demandes, la plus ancienne d'abord (pour traiter d'abord les plus anciennes).

    « Demandes en attente » : status=en_attente. 403 pour un autre rôle que la scolarité.
    """
    filters = RequestFilters(
        query=q, status=request_status, request_type=request_type, date_from=date_from, date_to=date_to
    )
    result = request_service.list_all(db, filters, page, page_size)
    items = [RequestListItemOut.model_validate(item) for item in result.items]
    return RequestPageOut(items=items, total=result.total, page=page, page_size=page_size)


@router.get("/me", response_model=list[RequestSummaryOut])
def my_requests(
    student: Student,
    db: Db,
    q: Annotated[str | None, Query(max_length=20, description="Numéro ou partie du numéro")] = None,
    request_status: Annotated[RequestStatus | None, Query(alias="status")] = None,
    request_type: Annotated[RequestType | None, Query(alias="type")] = None,
) -> list[AdminRequest]:
    """Mes demandes, la dernière mise à jour d'abord ; filtrées côté serveur à partir du jeton."""
    filters = RequestFilters(query=q, status=request_status, request_type=request_type)
    return request_service.list_mine(db, student, filters)


class RequestCountsOut(BaseModel):
    """Demandes de l'étudiant : déposées (toutes), puis par statut (SC-62)."""

    deposited: int
    en_attente: int
    en_cours: int
    infos_demandees: int  # une action est attendue de l'étudiant
    acceptee: int
    refusee: int
    terminee: int


class StudentSummaryOut(BaseModel):
    counts: RequestCountsOut
    latest: list[RequestSummaryOut]  # 5 au plus, la dernière mise à jour d'abord


@router.get("/me/summary", response_model=StudentSummaryOut)
def my_summary(student: Student, db: Db) -> StudentSummaryOut:
    """Accueil de l'étudiant (SC-62, EF-REQ-07) : ses demandes par statut et les dernières ; jamais celles
    des autres.
    """
    result = request_service.summary(db, student)
    by_status = {status.value: count for status, count in result.counts.items()}
    latest = [RequestSummaryOut.model_validate(item) for item in result.latest]
    return StudentSummaryOut(counts=RequestCountsOut(deposited=result.total, **by_status), latest=latest)


@router.post("", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def create_request(body: RequestCreate, student: Student, db: Db) -> AdminRequest:
    """Dépose une demande « En attente » au nom de l'étudiant connecté et renvoie son numéro.

    422 : description vide ; 403 : un autre rôle qu'étudiant.
    """
    return request_service.create_request(db, student, body.request_type, body.description)


class HistoryAuthorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    full_name: str
    role: Role


class HistoryLineOut(BaseModel):
    """Un changement de statut : ancien statut (aucun pour le dépôt), nouveau, commentaire, auteur, date."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    from_status: RequestStatus | None
    to_status: RequestStatus
    comment: str | None
    author: HistoryAuthorOut
    created_at: datetime


class AttachmentOut(BaseModel):
    """Une pièce jointe, sans son contenu : il se télécharge par l'API (SC-44)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    content_type: str
    size: int  # octets
    created_at: datetime
    uploaded_by: HistoryAuthorOut


class RequestDetailOut(RequestOut):
    history: list[HistoryLineOut]  # le plus récent d'abord (SC-39)
    attachments: list[AttachmentOut]  # dans l'ordre d'envoi (SC-44)


def detail_out(db: Session, request: AdminRequest) -> RequestDetailOut:
    """La demande et son historique : renvoyés par le détail et par chaque action de la scolarité."""
    history = [HistoryLineOut.model_validate(line) for line in request_service.list_history(db, request)]
    attachments = [AttachmentOut.model_validate(item) for item in attachment_service.list_for(db, request)]
    return RequestDetailOut(**RequestOut.model_validate(request).model_dump(), history=history, attachments=attachments)


@router.get("/{request_id}", response_model=RequestDetailOut)
def get_request(request_id: int, user: Viewer, db: Db) -> RequestDetailOut:
    """Le détail d'une demande et son historique, le plus récent d'abord.

    404 pour la demande d'un autre étudiant, même en modifiant l'URL (SC-36).
    """
    return detail_out(db, request_service.get_request(db, user, request_id))


@router.post("/{request_id}/take", response_model=RequestDetailOut)
def take_request(request_id: int, agent: Registrar, db: Db) -> RequestDetailOut:
    """Prise en charge : En attente → En cours de traitement ; l'agent connecté devient responsable.

    409 : la demande n'est plus « En attente » (transition absente du tableau 13).
    """
    return detail_out(db, request_workflow.take(db, agent, request_id))


def client_ip(http: Request) -> str | None:
    return http.client.host if http.client else None


class DecisionIn(BaseModel):
    """Commentaire visible par l'étudiant : facultatif pour une acceptation, obligatoire pour un refus
    et pour une demande de compléments (RG-15)."""

    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


@router.post("/{request_id}/accept", response_model=RequestDetailOut)
def accept_request(
    request_id: int, agent: Registrar, db: Db, http: Request, body: DecisionIn | None = None
) -> RequestDetailOut:
    """Acceptation : En cours de traitement → Acceptée ; message facultatif pour l'étudiant."""
    comment = body.comment if body else None
    request = request_workflow.decide(db, agent, request_id, True, comment, ip=client_ip(http))
    return detail_out(db, request)


@router.post("/{request_id}/refuse", response_model=RequestDetailOut)
def refuse_request(request_id: int, body: DecisionIn, agent: Registrar, db: Db, http: Request) -> RequestDetailOut:
    """Refus : En cours de traitement → Refusée, statut final. 422 sans motif (RG-15)."""
    request = request_workflow.decide(db, agent, request_id, False, body.comment, ip=client_ip(http))
    return detail_out(db, request)


@router.post("/{request_id}/ask-info", response_model=RequestDetailOut)
def ask_info(request_id: int, body: DecisionIn, agent: Registrar, db: Db) -> RequestDetailOut:
    """Compléments : En cours de traitement → Informations complémentaires demandées. 422 sans commentaire."""
    return detail_out(db, request_workflow.ask_info(db, agent, request_id, body.comment))


@router.post("/{request_id}/attachments", response_model=RequestDetailOut, status_code=status.HTTP_201_CREATED)
def upload_attachment(request_id: int, file: UploadFile, student: Student, db: Db) -> RequestDetailOut:
    """Envoi multipart d'une pièce (champ « file ») par l'étudiant, tant que la demande est en attente.

    RG-16 : 413 au-delà de 5 Mo, 415 pour un autre type réel que PDF, JPG ou PNG, 409 pour une 4e pièce.
    """
    content = file.file.read(attachment_service.MAX_BYTES + 1)  # un octet de trop suffit pour refuser
    return detail_out(db, attachment_service.attach(db, student, request_id, file.filename, content))


def content_disposition(filename: str) -> str:
    """Téléchargement, jamais affichage dans le navigateur ; nom accentué encodé (RFC 6266)."""
    fallback = "".join(char if char.isascii() and char not in '"\\' else "_" for char in filename)
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}"


@router.get("/{request_id}/attachments/{attachment_id}")
def download_attachment(request_id: int, attachment_id: int, user: Viewer, db: Db) -> Response:
    """Contenu d'une pièce, servi seulement par l'API après contrôle des droits ; 404 pour un autre étudiant."""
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
    """Complément de l'étudiant (multipart : « message » et/ou « file ») : la demande reprend son traitement.

    Seulement quand la scolarité a demandé des compléments (409 sinon) ; la pièce suit RG-16 comme dans SC-44.
    """
    content = file.file.read(attachment_service.MAX_BYTES + 1) if file else None
    filename = file.filename if file else None
    return detail_out(db, request_workflow.complete(db, student, request_id, message, filename, content))


@router.post("/{request_id}/close", response_model=RequestDetailOut)
def close_request(request_id: int, agent: Registrar, db: Db) -> RequestDetailOut:
    """Clôture une fois le document remis : Acceptée → Terminée, statut final. 409 depuis un autre statut."""
    return detail_out(db, request_workflow.close(db, agent, request_id))
