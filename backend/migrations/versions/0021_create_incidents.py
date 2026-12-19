"""Créer les tables des incidents et de leurs commentaires (SC-55)

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CATEGORIES = ("audiovisuel", "informatique", "electricite", "climatisation", "mobilier", "proprete", "autre")
STATUSES = ("ouvert", "en_cours", "resolu")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "incidents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("room_id", sa.Integer(), sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("reporter_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "category",
            sa.Enum(*CATEGORIES, name="incident_category", native_enum=False, length=30),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(*STATUSES, name="incident_status", native_enum=False, length=30),
            nullable=False,
        ),
        sa.Column("photo_filename", sa.String(length=255), nullable=True),
        sa.Column("photo_content_type", sa.String(length=50), nullable=True),
        sa.Column("photo_size", sa.Integer(), nullable=True),
        sa.Column("photo", sa.LargeBinary(), nullable=True),
        sa.Column("assignee_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("taken_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_incidents_status_created", "incidents", ["status", "created_at"])
    op.create_index("ix_incidents_reporter", "incidents", ["reporter_id"])
    op.create_index("ix_incidents_room", "incidents", ["room_id"])
    op.create_table(
        "incident_comments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "incident_id", sa.Integer(), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
    )
    op.create_index("ix_incident_comments_incident", "incident_comments", ["incident_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_incident_comments_incident", table_name="incident_comments")
    op.drop_table("incident_comments")
    op.drop_index("ix_incidents_room", table_name="incidents")
    op.drop_index("ix_incidents_reporter", table_name="incidents")
    op.drop_index("ix_incidents_status_created", table_name="incidents")
    op.drop_table("incidents")
