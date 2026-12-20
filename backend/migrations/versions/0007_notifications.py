"""Add participant inboxes without rewriting existing room data."""
from alembic import op
import sqlalchemy as sa

revision = "0007_notifications"
down_revision = "0006_finale"


def upgrade():
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), nullable=False),
        sa.Column("player_id", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("event_key", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["room_id", "player_id"], ["players.room_id", "players.id"]),
        sa.UniqueConstraint("room_id", "player_id", "kind", "event_key", name="notification_event"),
    )
    op.create_index("notification_inbox", "notifications", ["player_id", "created_at"])


def downgrade():
    op.drop_table("notifications")
