"""Demandes administratives des étudiants (SC-34 : EF-REQ-01, EF-REQ-02, RG-13).

Le dépôt crée la demande « En attente » avec son numéro DA-AAAA-NNNNN et la première ligne
de son historique (aucun statut → En attente).

SC-35 (EF-REQ-04, RG-14) : « Mes demandes ». Le filtre sur l'étudiant vient toujours du jeton,
jamais d'un paramètre : un étudiant ne voit que ses demandes.

SC-36 (EF-REQ-05, RG-14) : le détail d'une demande. Un étudiant n'ouvre que les siennes : pour
une autre, même existante, l'API répond 404, comme si elle n'existait pas. L'agent de scolarité
ouvre toutes les demandes.

SC-37 (EF-REQ-08) : l'agent de scolarité consulte toutes les demandes, les recherche par numéro
ou par e-mail de l'étudiant, les filtre par date, statut et type ; la plus ancienne d'abord.

SC-39 (EF-REQ-13) : l'historique d'une demande, du plus récent au plus ancien.
"""

from dataclasses import dataclass, replace
from datetime import date, time, timedelta

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from src.models.admin_request import REQUEST_NUMBER_SEQ, AdminRequest, RequestStatus, RequestType
from src.models.request_history import RequestHistory
from src.models.user import Role, User
from src.services import campus_clock, request_notices
from src.services.common import ServiceError

REQUEST_NOT_FOUND = "Demande introuvable."


def next_number(db: Session) -> str:
    """DA-AAAA-NNNNN : année du dépôt (heure du campus) et valeur suivante de la séquence PostgreSQL."""
    value = db.scalar(select(REQUEST_NUMBER_SEQ.next_value()))
    return f"DA-{campus_clock.now().year}-{value:05d}"


def create_request(db: Session, student: User, request_type: RequestType, description: str) -> AdminRequest:
    """Dépose une demande au nom de l'étudiant connecté ; nom et e-mail viennent de son compte."""
    request = AdminRequest(
        number=next_number(db),
        student=student,
        request_type=request_type,
        description=description.strip(),
        status=RequestStatus.EN_ATTENTE,
    )
    db.add(request)
    db.flush()  # attribue l'identifiant
    deposit = RequestHistory(request_id=request.id, from_status=None, to_status=RequestStatus.EN_ATTENTE)
    deposit.author_id = student.id
    db.add(deposit)
    request_notices.deposited(db, request)  # SC-49 : confirmation avec le numéro
    db.commit()
    return request


@dataclass
class RequestFilters:
    query: str | None = None  # numéro, ou partie du numéro : « 00042 »
    status: RequestStatus | None = None
    request_type: RequestType | None = None
    date_from: date | None = None  # déposée ce jour ou après (SC-37)
    date_to: date | None = None  # déposée ce jour ou avant


def apply_filters(statement: Select, filters: RequestFilters) -> Select:
    if filters.query and filters.query.strip():
        statement = statement.where(AdminRequest.number.ilike(f"%{filters.query.strip()}%"))
    if filters.status:
        statement = statement.where(AdminRequest.status == filters.status)
    if filters.request_type:
        statement = statement.where(AdminRequest.request_type == filters.request_type)
    # Dates de dépôt à l'heure du campus, bornes comprises
    if filters.date_from:
        statement = statement.where(AdminRequest.created_at >= campus_clock.at(filters.date_from, time(0)))
    if filters.date_to:
        day_after = filters.date_to + timedelta(days=1)
        statement = statement.where(AdminRequest.created_at < campus_clock.at(day_after, time(0)))
    return statement


def list_mine(db: Session, student: User, filters: RequestFilters) -> list[AdminRequest]:
    """Les demandes de l'étudiant connecté, la dernière mise à jour d'abord."""
    statement = select(AdminRequest).where(AdminRequest.student_id == student.id)
    statement = apply_filters(statement, filters).order_by(AdminRequest.updated_at.desc(), AdminRequest.id.desc())
    return list(db.scalars(statement))


LATEST_COUNT = 5  # dernières demandes de l'accueil étudiant (SC-62)


@dataclass
class StudentSummary:
    """Accueil de l'étudiant (SC-62) : ses demandes par statut et les dernières mises à jour."""

    counts: dict[RequestStatus, int]
    latest: list[AdminRequest]

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def summary(db: Session, student: User) -> StudentSummary:
    """Nombre de demandes de l'étudiant par statut (une requête groupée) et ses 5 dernières demandes."""
    grouped = select(AdminRequest.status, func.count()).where(AdminRequest.student_id == student.id)
    counts = {status: 0 for status in RequestStatus}
    counts.update({status: count for status, count in db.execute(grouped.group_by(AdminRequest.status))})
    latest = (
        select(AdminRequest)
        .where(AdminRequest.student_id == student.id)
        .order_by(AdminRequest.updated_at.desc(), AdminRequest.id.desc())
        .limit(LATEST_COUNT)
    )
    return StudentSummary(counts=counts, latest=list(db.scalars(latest)))


def get_request(db: Session, user: User, request_id: int) -> AdminRequest:
    """La demande, si l'utilisateur en est l'auteur ou travaille à la scolarité ; 404 sinon."""
    request = db.get(AdminRequest, request_id)
    if request is None or (user.role != Role.SCOLARITE and request.student_id != user.id):
        raise ServiceError(404, REQUEST_NOT_FOUND)
    return request


@dataclass
class RequestPage:
    items: list[AdminRequest]
    total: int  # nombre de demandes qui correspondent aux filtres, toutes pages confondues


def list_all(db: Session, filters: RequestFilters, page: int, page_size: int) -> RequestPage:
    """Toutes les demandes (scolarité), la plus ancienne d'abord, une page à la fois.

    La recherche porte sur le numéro ou sur l'e-mail de l'étudiant.
    """
    statement = select(AdminRequest).join(User, User.id == AdminRequest.student_id)
    statement = apply_filters(statement, replace(filters, query=None))
    if filters.query and filters.query.strip():
        pattern = f"%{filters.query.strip()}%"
        statement = statement.where(or_(AdminRequest.number.ilike(pattern), User.email.ilike(pattern)))
    total = db.scalar(select(func.count()).select_from(statement.subquery()))
    items = db.scalars(
        statement.order_by(AdminRequest.created_at, AdminRequest.id).offset((page - 1) * page_size).limit(page_size)
    )
    return RequestPage(items=list(items), total=total)


def list_history(db: Session, request: AdminRequest) -> list[RequestHistory]:
    """Les changements de statut de la demande, le plus récent d'abord ; jamais modifiés ni supprimés."""
    statement = (
        select(RequestHistory)
        .where(RequestHistory.request_id == request.id)
        .options(selectinload(RequestHistory.author))
        .order_by(RequestHistory.created_at.desc(), RequestHistory.id.desc())
    )
    return list(db.scalars(statement))
