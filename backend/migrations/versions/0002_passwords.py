"""Add room passwords. Existing recovery hashes are inert without an expiry."""
from alembic import op
import sqlalchemy as sa

revision = "0002_passwords"
down_revision = "0001_rooms"


def upgrade():
    op.add_column("players", sa.Column("password_hash", sa.Text()))
    op.add_column("players", sa.Column("reset_expires_at", sa.DateTime(timezone=True)))


def downgrade():
    raise RuntimeError("Downgrade would discard participant passwords")
