"""Record mission resolution times for carryover and daily limits."""
from alembic import op
import sqlalchemy as sa

revision = "0008_mission_resolution"
down_revision = "0007_notifications"


def upgrade():
    op.add_column("missions", sa.Column("resolved_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("missions", "resolved_at")
