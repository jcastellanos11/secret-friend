"""Separate voting close from activity cutoff and store anonymous finale notes."""
from alembic import op
import sqlalchemy as sa

revision = "0014_grand_finale"
down_revision = "0013_parallel_missions"


def upgrade():
    op.add_column("rooms", sa.Column("vote_close_time", sa.Time))
    op.create_table("final_notes",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), nullable=False),
        sa.Column("sender", sa.String(32), nullable=False),
        sa.Column("recipient", sa.String(32), nullable=False),
        sa.Column("slot", sa.Integer, nullable=False),
        sa.Column("body", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["room_id", "sender"], ["players.room_id", "players.id"]),
        sa.ForeignKeyConstraint(["room_id", "recipient"], ["players.room_id", "players.id"]),
        sa.UniqueConstraint("room_id", "sender", "slot"),
        sa.CheckConstraint("slot BETWEEN 1 AND 50 AND sender <> recipient"))
    op.create_index("final_notes_inbox", "final_notes", ["room_id", "recipient", "created_at", "id"])
    condition = "kind IN ('photo','mission','note','comment','final_note')"
    if op.get_context().dialect.name == "sqlite":
        with op.batch_alter_table("reports", table_args=[
            sa.CheckConstraint("reporter <> subject AND reviewer <> subject AND reviewer <> reporter"),
            sa.CheckConstraint("action IN ('dismiss','remove','warn','expel')"),
        ]) as batch:
            batch.drop_constraint("reports_kind_check", type_="check")
            batch.create_check_constraint("reports_kind_check", condition)
    else:
        op.drop_constraint("reports_kind_check", "reports", type_="check")
        op.create_check_constraint("reports_kind_check", "reports", condition)


def downgrade():
    raise RuntimeError("Restore a backup to preserve the finale notes and schedules.")
