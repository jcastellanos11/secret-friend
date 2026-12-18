"""Rooms, credentials and room-scoped assignments."""
from alembic import op
import sqlalchemy as sa

revision = "0001_rooms"
down_revision = None


def upgrade():
    op.create_table(
        "rooms",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("invite", sa.String(43), unique=True, nullable=False),
        sa.Column("days", sa.Integer, nullable=False),
        sa.Column("capacity", sa.Integer, nullable=False),
        sa.Column("timezone", sa.String(100), nullable=False),
        sa.Column("start_date", sa.Date, nullable=False),
        sa.Column("vote_time", sa.Time, nullable=False),
        sa.Column("reveal_time", sa.Time, nullable=False),
        sa.Column("minimum", sa.Numeric(12, 2)),
        sa.Column("maximum", sa.Numeric(12, 2)),
        sa.Column("currency", sa.String(3)),
        sa.Column("drawn_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("days BETWEEN 5 AND 14 AND capacity BETWEEN 4 AND 20"),
        sa.CheckConstraint("vote_time < reveal_time"),
        sa.CheckConstraint(
            "(minimum IS NULL AND maximum IS NULL AND currency IS NULL) OR "
            "(minimum IS NOT NULL AND maximum IS NOT NULL AND currency IS NOT NULL "
            "AND minimum >= 0 AND maximum >= minimum AND maximum > 0)"
        ),
    )

    op.create_table(
        "players",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), nullable=False),
        sa.Column("nickname", sa.String(32), nullable=False),
        sa.Column("name_key", sa.Text, nullable=False),
        sa.Column("avatar", sa.String(12), nullable=False),
        sa.Column("wishlist", sa.String(500), nullable=False),
        sa.Column("role", sa.String(12), nullable=False),
        sa.Column("session_hash", sa.String(64), unique=True, nullable=False),
        sa.Column("recovery_hash", sa.String(64), unique=True, nullable=False),
        sa.UniqueConstraint("room_id", "id"),
        sa.UniqueConstraint("room_id", "name_key"),
        sa.CheckConstraint("role IN ('host','player','nominee','moderator')"),
    )
    for name, condition in [
        ("single_host", "role = 'host'"),
        ("single_secondary", "role IN ('nominee','moderator')"),
    ]:
        op.create_index(name, "players", ["room_id"], unique=True,
                 postgresql_where=sa.text(condition), sqlite_where=sa.text(condition))

    op.create_table(
        "assignments",
        sa.Column("room_id", sa.String(32), primary_key=True),
        sa.Column("giver", sa.String(32), primary_key=True),
        sa.Column("recipient", sa.String(32), nullable=False),
        sa.UniqueConstraint("room_id", "recipient"),
        sa.CheckConstraint("giver <> recipient"),
        sa.ForeignKeyConstraint(["room_id", "giver"], ["players.room_id", "players.id"]),
        sa.ForeignKeyConstraint(["room_id", "recipient"], ["players.room_id", "players.id"]),
    )


def downgrade():
    op.drop_table("assignments")
    op.drop_table("players")
    op.drop_table("rooms")
