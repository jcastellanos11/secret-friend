"""Allow multiple unresolved ordinary missions within the existing daily quota."""
from alembic import op
import sqlalchemy as sa

revision = "0013_parallel_missions"
down_revision = "0012_gallery_thumbnails"

pending = sa.text("status IN ('offered','accepted','submitted')")


def upgrade():
    op.create_index("pending_missions_by_giver", "missions", ["room_id", "giver"],
                    postgresql_where=pending, sqlite_where=pending)
    op.drop_index("one_pending_mission", table_name="missions")


def downgrade():
    # Fail if parallel missions are still open, without deleting or changing their data.
    op.create_index("one_pending_mission", "missions", ["room_id", "giver"], unique=True,
                    postgresql_where=pending, sqlite_where=pending)
    op.drop_index("pending_missions_by_giver", table_name="missions")
