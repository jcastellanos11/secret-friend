"""Private gallery reactions, comments and comment reporting."""
from alembic import op
import sqlalchemy as sa

revision = "0011_gallery_social"
down_revision = "0010_compensation_missions"


def upgrade():
    kinds = "kind IN ('photo','mission','note','comment')"
    if op.get_context().dialect.name == "sqlite":
        # SQLite recreates the table and omits its original unnamed checks.
        with op.batch_alter_table("reports", table_args=[
            sa.CheckConstraint("reporter <> subject AND reviewer <> subject AND reviewer <> reporter"),
            sa.CheckConstraint("action IN ('dismiss','remove','warn','expel')"),
        ]) as batch:
            batch.create_check_constraint("reports_kind_check", kinds)
    else:
        op.drop_constraint("reports_kind_check", "reports", type_="check")
        op.create_check_constraint("reports_kind_check", "reports", kinds)

    op.create_table(
        "gallery_reactions",
        sa.Column("room_id", sa.String(32), primary_key=True),
        sa.Column("photo_id", sa.String(32), primary_key=True),
        sa.Column("author_id", sa.String(32), primary_key=True),
        sa.Column("reaction", sa.String(10), nullable=False),
        sa.ForeignKeyConstraint(["room_id", "author_id"], ["players.room_id", "players.id"]),
        sa.CheckConstraint("reaction IN ('angry','sick','heart','laugh','confused')"),
    )
    op.create_table(
        "gallery_comments",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("room_id", sa.String(32), nullable=False),
        sa.Column("photo_id", sa.String(32), nullable=False),
        sa.Column("author_id", sa.String(32), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["room_id", "author_id"], ["players.room_id", "players.id"]),
        sa.CheckConstraint("length(body) BETWEEN 1 AND 300"),
    )
    op.create_index("gallery_comments_photo", "gallery_comments", ["room_id", "photo_id", "created_at"])


def downgrade():
    raise RuntimeError("Restore a backup to preserve gallery interactions and moderation history.")
