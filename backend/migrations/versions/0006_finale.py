"""Private ballots, final settlement, award eligibility and gathering photos."""
from alembic import op
import sqlalchemy as sa

revision = "0006_finale"
down_revision = "0005_moderation"


def upgrade():
    op.add_column("rooms", sa.Column("teasing", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("missions", sa.Column("was_accepted", sa.Boolean, nullable=False, server_default=sa.false()))
    op.execute("UPDATE missions SET was_accepted = true WHERE status = 'accepted'")
    op.create_table(
        "votes",
        sa.Column("room_id", sa.String(32), primary_key=True),
        sa.Column("voter", sa.String(32), primary_key=True),
        sa.Column("guess", sa.String(32)),
        sa.Column("favorite", sa.String(32)),
        sa.ForeignKeyConstraint(["room_id", "voter"], ["players.room_id", "players.id"]),
        sa.ForeignKeyConstraint(["room_id", "guess"], ["players.room_id", "players.id"]),
        sa.ForeignKeyConstraint(["room_id", "favorite"], ["players.room_id", "players.id"]),
        sa.CheckConstraint("guess <> voter AND favorite <> voter"),
    )
    op.create_table(
        "finals",
        sa.Column("room_id", sa.String(32), sa.ForeignKey("rooms.id"), primary_key=True),
        sa.Column("standings", sa.JSON, nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "meeting_photos",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), nullable=False),
        sa.Column("uploader", sa.String(32), nullable=False),
        sa.Column("jpeg", sa.LargeBinary, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["room_id", "uploader"], ["players.room_id", "players.id"]),
    )



def downgrade():
    raise RuntimeError("Restore a backup to preserve ballots and final scores.")
