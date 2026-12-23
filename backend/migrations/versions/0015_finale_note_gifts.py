"""Add optional virtual gifts to finale notes."""
from alembic import op
import sqlalchemy as sa

revision = "0015_finale_note_gifts"
down_revision = "0014_grand_finale"


def upgrade():
    op.add_column("final_notes", sa.Column("sweet", sa.String(16)))


def downgrade():
    raise RuntimeError("Restore a backup to preserve finale note gifts.")
