"""Création de la liste d'attente sur les créneaux occupés"""

from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "waitlist_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("room_id", sa.Integer(), sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("end_at > start_at", name="ck_waitlist_end_after_start"),
        sa.UniqueConstraint("user_id", "room_id", "start_at", "end_at", name="uq_waitlist_user_slot"),
    )
    op.create_index("ix_waitlist_room_start", "waitlist_entries", ["room_id", "start_at"])


def downgrade() -> None:
    op.drop_index("ix_waitlist_room_start", table_name="waitlist_entries")
    op.drop_table("waitlist_entries")
