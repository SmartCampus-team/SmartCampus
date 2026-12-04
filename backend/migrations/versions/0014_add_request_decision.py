"""Ajouter la décision de la scolarité sur une demande (SC-40)

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-24

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("admin_requests", sa.Column("response", sa.Text(), nullable=True))
    op.add_column("admin_requests", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "admin_requests", sa.Column("decided_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("admin_requests", "decided_by_id")
    op.drop_column("admin_requests", "decided_at")
    op.drop_column("admin_requests", "response")
