"""Ajouter l'agent responsable d'une demande (SC-38)

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-24

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("admin_requests", sa.Column("agent_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("admin_requests", "agent_id")
