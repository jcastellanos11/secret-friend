"""Track host publication without rewriting final results."""
from alembic import op
import sqlalchemy as sa

revision = "0016_final_publication"
down_revision = "0015_finale_note_gifts"


def upgrade():
    op.add_column("finals", sa.Column("published_at", sa.DateTime(timezone=True)))
    op.execute(sa.text("UPDATE finals SET published_at = settled_at"))


def downgrade():
    raise RuntimeError("Restore a backup to preserve final publication status.")
