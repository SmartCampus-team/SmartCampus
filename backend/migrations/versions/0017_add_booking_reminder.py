"""L'ajout d'un indicateur (rappel envoyé) pour les réservations"""

from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    op.add_column("bookings", sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True))

def downgrade() -> None:
    op.drop_column("bookings", "reminder_sent_at")
