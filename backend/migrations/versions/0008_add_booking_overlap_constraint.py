"""Interdire les réservations qui se chevauchent"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OCCUPYING = "('en_attente', 'confirmee')"


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute(
        f"""
        UPDATE bookings AS b SET status = 'annulee'
        WHERE b.status IN {OCCUPYING} AND EXISTS (
            SELECT 1 FROM bookings AS o
            WHERE o.room_id = b.room_id AND o.id < b.id AND o.status IN {OCCUPYING}
              AND o.start_at < b.end_at AND o.end_at > b.start_at
        )
        """
    )
    op.execute(
        f"""
        ALTER TABLE bookings ADD CONSTRAINT ex_bookings_no_overlap
        EXCLUDE USING gist (room_id WITH =, tstzrange(start_at, end_at) WITH &&)
        WHERE (status IN {OCCUPYING})
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("ex_bookings_no_overlap", "bookings")
