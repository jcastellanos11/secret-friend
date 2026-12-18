"""Room safety and independently addressed gallery images."""
from alembic import op
import sqlalchemy as sa

revision = "0005_moderation"
down_revision = "0004_gameplay"


def upgrade():
    op.add_column("players", sa.Column("expelled_at", sa.DateTime(timezone=True)))
    op.add_column("assignments", sa.Column("suspended", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("evidence", sa.Column("photo_id", sa.String(32)))
    random_id = ("lower(hex(randomblob(16)))" if op.get_context().dialect.name == "sqlite"
                 else "replace(gen_random_uuid()::text, '-', '')")
    op.execute("UPDATE evidence SET photo_id = " + random_id)
    op.create_index("unique_photo", "evidence", ["photo_id"], unique=True)
    op.create_table(
        "reports",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), nullable=False),
        sa.Column("reporter", sa.String(32), nullable=False),
        sa.Column("subject", sa.String(32), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("ref", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewer", sa.String(32)),
        sa.Column("action", sa.String(12)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["room_id", "reporter"], ["players.room_id", "players.id"]),
        sa.ForeignKeyConstraint(["room_id", "subject"], ["players.room_id", "players.id"]),
        sa.ForeignKeyConstraint(["room_id", "reviewer"], ["players.room_id", "players.id"]),
        sa.UniqueConstraint("room_id", "reporter", "kind", "ref"),
        sa.CheckConstraint("reporter <> subject AND reviewer <> subject AND reviewer <> reporter"),
        sa.CheckConstraint("kind IN ('photo','mission','note')"),
        sa.CheckConstraint("action IN ('dismiss','remove','warn','expel')"),
    )


def downgrade():
    raise RuntimeError("Restore a backup to preserve the moderation audit trail.")
