"""Store private mission thumbnails beside their original photos."""
from alembic import op
import sqlalchemy as sa

revision = "0012_gallery_thumbnails"
down_revision = "0011_gallery_social"


def upgrade():
    for table in ("evidence", "compensation_missions"):
        op.add_column(table, sa.Column("thumbnail", sa.LargeBinary))
        op.add_column(table, sa.Column("image_version", sa.String(32)))


def downgrade():
    for table in ("compensation_missions", "evidence"):
        op.drop_column(table, "image_version")
        op.drop_column(table, "thumbnail")
