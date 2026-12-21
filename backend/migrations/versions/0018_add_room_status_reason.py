"""L'ajout d'un motif de mise hors service des salles"""

from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    op.add_column("rooms", sa.Column("status_reason", sa.String(length=200), nullable=True))

def downgrade() -> None:
    op.drop_column("rooms", "status_reason")
