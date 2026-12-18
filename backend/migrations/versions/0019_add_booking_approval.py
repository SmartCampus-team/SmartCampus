"""Ajouter la validation des demandes d'amphithéâtre et hors quota (SC-50)

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("bookings", sa.Column("approval_reason", sa.String(length=200), nullable=True))
    op.add_column("bookings", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("bookings", sa.Column("decided_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("bookings", sa.Column("decision_reason", sa.String(length=200), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("bookings", "decision_reason")
    op.drop_column("bookings", "decided_by_id")
    op.drop_column("bookings", "decided_at")
    op.drop_column("bookings", "approval_reason")
