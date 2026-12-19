"""Ajouter les paramètres du délai de check-in et du délai d'alerte des demandes (SC-59)

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0022"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Valeurs du cahier des charges ; modifiables par l'écran « Paramètres » (EF-ADMIN-01)
NEW_SETTINGS = [
    {
        "key": "checkin_delay_minutes",
        "value": "15",
        "description": "Sans check-in N minutes après le début, la réservation est libérée (RG-06, SC-10)",
    },
    {
        "key": "request_alert_working_days",
        "value": "3",
        "description": "Une demande en attente depuis plus de N jours ouvrés est signalée (RG-17, SC-66)",
    },
]


def upgrade() -> None:
    """Upgrade schema."""
    settings = sa.table("settings", sa.column("key"), sa.column("value"), sa.column("description"))
    op.bulk_insert(settings, NEW_SETTINGS)


def downgrade() -> None:
    """Downgrade schema."""
    keys = ", ".join(f"'{item['key']}'" for item in NEW_SETTINGS)
    op.execute(f"DELETE FROM settings WHERE key IN ({keys})")
