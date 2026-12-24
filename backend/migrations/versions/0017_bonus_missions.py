"""Independent host bonus missions and private photographic evidence."""
from alembic import op
import sqlalchemy as sa

revision = "0017_bonus_missions"
down_revision = "0016_final_publication"


def upgrade():
    op.create_table("bonus_missions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), nullable=False),
        sa.Column("player_id", sa.String(32), nullable=False),
        sa.Column("day", sa.Integer, nullable=False),
        sa.Column("prompt", sa.JSON, nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("completion_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("jpeg", sa.LargeBinary),
        sa.Column("thumbnail", sa.LargeBinary),
        sa.Column("image_version", sa.String(32)),
        sa.Column("review_id", sa.String(32), unique=True),
        sa.Column("reviewer", sa.String(32), nullable=False),
        sa.Column("review_deadline", sa.DateTime(timezone=True)),
        sa.Column("rating", sa.Integer),
        sa.ForeignKeyConstraint(["room_id", "player_id"], ["players.room_id", "players.id"]),
        sa.ForeignKeyConstraint(["room_id", "reviewer"], ["players.room_id", "players.id"]),
        sa.CheckConstraint("day BETWEEN 1 AND 14"),
        sa.CheckConstraint("status IN ('offered','submitted','rated','auto_rated','expired')"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5"),
        sa.CheckConstraint("(rating IS NOT NULL) = (status IN ('rated','auto_rated'))"))
    op.create_index("bonus_room_status", "bonus_missions", ["room_id", "status"])


def downgrade():
    raise RuntimeError("Restore a backup to preserve bonus missions.")
