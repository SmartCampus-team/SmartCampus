"""L'ajout de la décision de la scolarité sur une demande"""

from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    op.add_column("admin_requests", sa.Column("response", sa.Text(), nullable=True))
    op.add_column("admin_requests", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "admin_requests", sa.Column("decided_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("admin_requests", "decided_by_id")
    op.drop_column("admin_requests", "decided_at")
    op.drop_column("admin_requests", "response")
