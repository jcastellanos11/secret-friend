"""Map each existing player to a separate account, retaining all player IDs."""
import secrets
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "0003_accounts"
down_revision = "0002_passwords"


def upgrade():
    accounts = op.create_table(
        "accounts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("username", sa.String(48), nullable=False),
        sa.Column("name_key", sa.Text, nullable=False, unique=True),
        sa.Column("password_hash", sa.Text),
        sa.Column("session_hash", sa.String(64), unique=True),
        sa.Column("recovery_hash", sa.String(64), unique=True),
    )
    op.add_column("rooms", sa.Column("code", sa.String(6)))
    op.execute("ALTER TABLE players ADD COLUMN account_id VARCHAR(32) REFERENCES accounts(id)")
    db = op.get_bind()
    rooms = sa.table("rooms", sa.column("id"), sa.column("code"))
    players = sa.table("players", *(sa.column(c) for c in (
        "id", "account_id", "nickname", "name_key", "password_hash",
        "session_hash", "recovery_hash", "reset_expires_at")))
    codes = set()
    for room_id in db.scalars(sa.select(rooms.c.id)).all():
        while True:
            code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
            if code not in codes:
                codes.add(code)
                break
        db.execute(rooms.update().where(rooms.c.id == room_id).values(code=code))

    rows = db.execute(sa.select(players).order_by(players.c.id)).all()
    reserved = {p.name_key for p in rows}
    used = set()
    for p in rows:
        username, key = p.nickname, p.name_key
        if key in used:
            suffix = 2
            while f"{p.name_key}~{suffix}" in reserved or f"{p.name_key}~{suffix}" in used:
                suffix += 1
            username, key = f"{p.nickname}~{suffix}", f"{p.name_key}~{suffix}"
        used.add(key)
        account_id = uuid4().hex
        db.execute(accounts.insert().values(
            id=account_id, username=username, name_key=key, password_hash=p.password_hash,
            session_hash=p.session_hash))
        # Retire the old non-null credential slots. No admin-issued link transfers.
        db.execute(players.update().where(players.c.id == p.id).values(
            account_id=account_id, password_hash=None, reset_expires_at=None,
            session_hash=secrets.token_hex(32), recovery_hash=secrets.token_hex(32)))
    if db.dialect.name == "postgresql":
        op.alter_column("players", "account_id", nullable=False)
        op.alter_column("rooms", "code", nullable=False)
    op.create_index("room_code", "rooms", ["code"], unique=True)
    op.create_index("one_membership", "players", ["account_id", "room_id"], unique=True)


def downgrade():
    raise RuntimeError("Multiple memberships cannot be downgraded safely")
