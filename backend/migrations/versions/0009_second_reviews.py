"""Store one anonymous second review per mission."""
from alembic import op
import sqlalchemy as sa

revision = "0009_second_reviews"
down_revision = "0008_mission_resolution"


def upgrade():
    op.create_table(
        "second_reviews",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), nullable=False),
        sa.Column("mission_id", sa.String(32), sa.ForeignKey("missions.id"), nullable=False, unique=True),
        sa.Column("reviewer", sa.String(32), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("rating", sa.Integer),
        sa.ForeignKeyConstraint(["room_id", "reviewer"], ["players.room_id", "players.id"]),
        sa.CheckConstraint("status IN ('pending', 'completed', 'expired')"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5"),
        sa.CheckConstraint("(rating IS NOT NULL) = (status = 'completed')"),
    )
    op.create_index("second_reviews_room_status", "second_reviews", ["room_id", "status"])


def downgrade():
    raise RuntimeError("Restore a backup to preserve second reviews and their score adjustments.")
