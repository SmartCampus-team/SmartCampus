"""Historique des actions sensibles (SC-60 : EF-ADMIN-02, ENF-14).

L'administrateur consulte les lignes d'AuditLog, de la plus récente à la plus ancienne, filtrées par
acteur, type d'action et période, une page à la fois. Lecture seule : ce routeur n'a que des routes GET,
et aucune autre route ne modifie ni ne supprime une ligne.
"""

from datetime import date as Date
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.database import get_db
from src.models.audit_log import AuditLog
from src.models.user import Role, User
from src.services import audit_service
from src.services.audit_service import AuditFilters

router = APIRouter(prefix="/api/audit", tags=["audit"])

Admin = Annotated[User, Depends(require_roles(Role.ADMINISTRATEUR))]
Db = Annotated[Session, Depends(get_db)]


class AuditLineOut(BaseModel):
    id: int
    created_at: datetime
    actor_email: str | None
    actor_name: str | None  # None pour un e-mail inconnu (échec de connexion…)
    action: str
    action_label: str
    target: str | None
    ip_address: str | None


class AuditPageOut(BaseModel):
    items: list[AuditLineOut]
    total: int  # toutes pages confondues
    page: int
    page_size: int


class ActionOut(BaseModel):
    action: str
    label: str


def line_out(line: AuditLog) -> AuditLineOut:
    return AuditLineOut(
        id=line.id,
        created_at=line.created_at,
        actor_email=line.actor_email,
        actor_name=line.actor.full_name if line.actor else None,
        action=line.action,
        action_label=audit_service.label(line.action),
        target=line.target,
        ip_address=line.ip_address,
    )


@router.get("", response_model=AuditPageOut)
def audit_log(
    _: Admin,
    db: Db,
    actor: Annotated[str | None, Query(max_length=120, description="Partie de l'e-mail ou du nom")] = None,
    action: Annotated[str | None, Query(max_length=50)] = None,
    date_from: Annotated[Date | None, Query(description="Ce jour ou après (heure du campus)")] = None,
    date_to: Annotated[Date | None, Query(description="Ce jour ou avant (heure du campus)")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AuditPageOut:
    """Lignes d'AuditLog, la plus récente d'abord ; 422 si la période est inversée, 403 pour un autre rôle."""
    filters = AuditFilters(actor=actor, action=action or None, date_from=date_from, date_to=date_to)
    result = audit_service.search(db, filters, page, page_size)
    items = [line_out(line) for line in result.items]
    return AuditPageOut(items=items, total=result.total, page=page, page_size=page_size)


@router.get("/actions", response_model=list[ActionOut])
def audit_actions(_: Admin, db: Db) -> list[ActionOut]:
    """Types d'action proposés par le filtre, avec leur libellé."""
    return [ActionOut(action=action, label=audit_service.label(action)) for action in audit_service.actions(db)]
