"""Demandes administratives : dépôt (SC-34 : EF-REQ-01, EF-REQ-02, RG-13), « Mes demandes »
(SC-35 : EF-REQ-04, RG-14), détail (SC-36 : EF-REQ-05, RG-14), liste de la scolarité (SC-37 : EF-REQ-08)
et traitement par la scolarité (SC-38 : EF-REQ-09, RG-13), avec l'historique des statuts (SC-39 : EF-REQ-13),
décision : acceptation ou refus motivé (SC-40 : EF-REQ-11, RG-15, ENF-18) et demande de compléments
(SC-41 : EF-REQ-10, RG-15).

Aucune route ne modifie ni ne supprime une ligne d'historique."""

from datetime import date as Date
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.database import get_db
from src.models.admin_request import AdminRequest, RequestStatus, RequestType
from src.models.user import Role, User
from src.services import request_service, request_workflow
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


class RequestDetailOut(RequestOut):
    history: list[HistoryLineOut]  # le plus récent d'abord (SC-39)


def detail_out(db: Session, request: AdminRequest) -> RequestDetailOut:
    """La demande et son historique : renvoyés par le détail et par chaque action de la scolarité."""
    history = [HistoryLineOut.model_validate(line) for line in request_service.list_history(db, request)]
    return RequestDetailOut(**RequestOut.model_validate(request).model_dump(), history=history)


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
