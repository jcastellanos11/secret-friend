"""Store compensation opportunities without rewriting historical scores."""
from alembic import op
import sqlalchemy as sa

revision = "0010_compensation_missions"
down_revision = "0009_second_reviews"


def upgrade():
    op.create_table(
        "compensation_config",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1"),
    )
    op.create_table(
        "compensation_batches",
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), primary_key=True),
        sa.Column("source_day", sa.Integer, primary_key=True),
    )
    op.create_table(
        "compensation_missions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), nullable=False),
        sa.Column("source_day", sa.Integer, nullable=False),
        sa.Column("player_id", sa.String(32), nullable=False),
        sa.Column("slot", sa.Integer, nullable=False),
        sa.Column("day", sa.Integer, nullable=False),
        sa.Column("prompt", sa.JSON, nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("jpeg", sa.LargeBinary),
        sa.Column("review_id", sa.String(32), unique=True),
        sa.Column("reviewer", sa.String(32)),
        sa.Column("review_deadline", sa.DateTime(timezone=True)),
        sa.Column("rating", sa.Integer),
        sa.ForeignKeyConstraint(["room_id", "source_day"], ["compensation_batches.room_id", "compensation_batches.source_day"]),
        sa.ForeignKeyConstraint(["room_id", "player_id"], ["players.room_id", "players.id"]),
        sa.ForeignKeyConstraint(["room_id", "reviewer"], ["players.room_id", "players.id"]),
        sa.UniqueConstraint("room_id", "source_day", "player_id", "slot", name="compensation_slot"),
        sa.CheckConstraint("slot BETWEEN 1 AND 3 AND day BETWEEN 1 AND 14"),
        sa.CheckConstraint("status IN ('offered','submitted','rated','auto_rated','expired')"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5"),
        sa.CheckConstraint("(rating IS NOT NULL) = (status IN ('rated','auto_rated'))"),
    )
    op.execute("INSERT INTO compensation_config (id, activated_at) VALUES (1, CURRENT_TIMESTAMP)")


def downgrade():
    raise RuntimeError("Restore a backup to preserve compensation missions and their scores.")
