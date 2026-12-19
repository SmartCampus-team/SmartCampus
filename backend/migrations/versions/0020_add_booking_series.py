"""Ajouter les réservations récurrentes hebdomadaires et la fin du semestre (SC-52)

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEMESTER_KEY = "semester_end_date"


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("bookings", sa.Column("series_id", sa.String(length=36), nullable=True))
    op.create_index("ix_bookings_series_id", "bookings", ["series_id"])
    # Fin du semestre (RG-04) : une série ne la dépasse pas ; modifiable par l'écran « Paramètres » (SC-59)
    settings = sa.table("settings", sa.column("key"), sa.column("value"), sa.column("description"))
    description = "Fin du semestre (AAAA-MM-JJ) : dernière date d'une réservation récurrente (RG-04)"
    op.bulk_insert(settings, [{"key": SEMESTER_KEY, "value": "2027-01-30", "description": description}])


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(f"DELETE FROM settings WHERE key = '{SEMESTER_KEY}'")
    op.drop_index("ix_bookings_series_id", table_name="bookings")
    op.drop_column("bookings", "series_id")
