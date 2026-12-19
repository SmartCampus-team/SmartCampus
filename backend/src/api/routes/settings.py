"""Paramètres des règles de gestion (SC-59 : EF-ADMIN-01, RG-03 à RG-07, RG-17).

L'administrateur lit et modifie les valeurs ; elles s'appliquent à l'action suivante, sans redémarrage.
Chaque modification écrit l'ancienne et la nouvelle valeur dans AuditLog. Tout autre rôle reçoit 403.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.deps import require_roles
from src.api.routes.users import client_ip
from src.database import get_db
from src.models.setting import Setting
from src.models.user import Role, User
from src.services import setting_service
from src.services.setting_service import Rule, SettingKind

router = APIRouter(prefix="/api/settings", tags=["settings"])

Admin = Annotated[User, Depends(require_roles(Role.ADMINISTRATEUR))]
Db = Annotated[Session, Depends(get_db)]


class SettingOut(BaseModel):
    key: str
    label: str
    description: str
    group: str  # « Réservations des salles » ou « Demandes administratives »
    rule: str  # règle du cahier des charges : RG-04…
    kind: SettingKind
    unit: str
    maximum: int | None
    value: str
    updated_at: datetime


class SettingsUpdate(BaseModel):
    # Nouvelles valeurs, par clé ; seules les clés envoyées changent
    values: dict[str, Annotated[str, Field(max_length=100)]] = Field(min_length=1)


def setting_out(rule: Rule, setting: Setting) -> SettingOut:
    return SettingOut(
        key=setting.key,
        label=rule.label,
        description=setting.description,
        group=rule.group,
        rule=rule.rule,
        kind=rule.kind,
        unit=rule.unit,
        maximum=rule.maximum,
        value=setting.value,
        updated_at=setting.updated_at,
    )


@router.get("", response_model=list[SettingOut])
def list_settings(admin: Admin, db: Db) -> list[SettingOut]:
    """Chaque règle et sa valeur, dans l'ordre de l'écran « Paramètres »."""
    return [setting_out(rule, setting) for rule, setting in setting_service.list_settings(db)]


@router.put("", response_model=list[SettingOut])
def update_settings(body: SettingsUpdate, admin: Admin, db: Db, http: Request) -> list[SettingOut]:
    """Enregistre les valeurs envoyées, toutes ou aucune : 422 avec la raison pour une valeur refusée
    (nulle, négative, trop grande, date passée ou clé inconnue).
    """
    updated = setting_service.update(db, admin, body.values, ip=client_ip(http))
    return [setting_out(rule, setting) for rule, setting in updated]
