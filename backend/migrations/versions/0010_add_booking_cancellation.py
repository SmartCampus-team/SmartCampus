"""L'ajout de la date et le motif d'annulation des réservations, et le délai d'annulation"""

from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTICE_KEY = "cancellation_notice_hours"

def upgrade() -> None:
    op.add_column("bookings", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("bookings", sa.Column("cancel_reason", sa.String(length=200), nullable=True))
    settings = sa.table("settings", sa.column("key"), sa.column("value"), sa.column("description"))
    op.bulk_insert(
        settings,
        [{"key": NOTICE_KEY, "value": "2", "description": "Annulation possible jusqu'à N heures avant le début (RG-05)"}],
    )


def downgrade() -> None:
    op.execute(f"DELETE FROM settings WHERE key = '{NOTICE_KEY}'")
    op.drop_column("bookings", "cancel_reason")
    op.drop_column("bookings", "cancelled_at")
