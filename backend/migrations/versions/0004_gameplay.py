"""Private daily gameplay, evidence and scoring."""
from alembic import op
import sqlalchemy as sa

revision = "0004_gameplay"
down_revision = "0003_accounts"


def upgrade():
    op.create_table(
        "notes",
        sa.Column("room_id", sa.String(32), primary_key=True),
        sa.Column("giver", sa.String(32), primary_key=True),
        sa.Column("day", sa.Integer, primary_key=True),
        sa.Column("body", sa.String(500), nullable=False),
        sa.Column("sweet", sa.String(16)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["room_id", "giver"], ["assignments.room_id", "assignments.giver"]),
        sa.CheckConstraint("day BETWEEN 1 AND 14"),
    )

    op.create_table(
        "missions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), nullable=False),
        sa.Column("giver", sa.String(32), nullable=False),
        sa.Column("day", sa.Integer, nullable=False),
        sa.Column("attempt", sa.Integer, nullable=False),
        sa.Column("catalog_id", sa.String(64)),
        sa.Column("prompt", sa.JSON, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("rating", sa.Integer),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("rated_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["room_id", "giver"], ["assignments.room_id", "assignments.giver"]),
        sa.UniqueConstraint("room_id", "giver", "day", "attempt"),
        sa.CheckConstraint("day BETWEEN 1 AND 14 AND attempt BETWEEN 1 AND 8"),
        sa.CheckConstraint("status IN ('offered','accepted','submitted','rated','auto_rated',"
                           "'rejected','protected','expired')"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5"),
        sa.CheckConstraint("(rating IS NOT NULL) = (status IN ('rated','auto_rated'))"),
    )
    pending = sa.text("status IN ('offered','accepted','submitted')")
    op.create_index("one_pending_mission", "missions", ["room_id", "giver"], unique=True,
             postgresql_where=pending, sqlite_where=pending)

    op.create_table(
        "evidence",
        sa.Column("mission_id", sa.String(32), sa.ForeignKey("missions.id"), primary_key=True),
        sa.Column("jpeg", sa.LargeBinary, nullable=False),
    )

    op.create_table(
        "score_events",
        sa.Column("room_id", sa.String(32), primary_key=True),
        sa.Column("player_id", sa.String(32), primary_key=True),
        sa.Column("day", sa.Integer, primary_key=True),
        sa.Column("event", sa.String(64), primary_key=True),
        sa.Column("amount", sa.Integer, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["room_id", "player_id"], ["players.room_id", "players.id"]),
    )

    op.create_table(
        "settlements",
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), primary_key=True),
        sa.Column("day", sa.Integer, primary_key=True),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    raise RuntimeError("Downgrade would discard gameplay data")
