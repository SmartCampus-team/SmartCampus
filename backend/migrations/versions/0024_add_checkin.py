"""Ajout de la confirmation de présence et de la suspension du droit de réserver"""

from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("bookings", sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("booking_suspended_until", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE bookings SET checked_in_at = start_at WHERE status = 'confirmee' AND start_at <= now()")


def downgrade() -> None:
    op.drop_column("users", "booking_suspended_until")
    op.drop_column("bookings", "checked_in_at")
