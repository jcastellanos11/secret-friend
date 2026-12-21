from contextlib import contextmanager
from functools import lru_cache
from hashlib import sha256
import secrets
import unicodedata
from types import SimpleNamespace
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError

from . import schemas as s
from .db import database_engine
from .passwords import hash_password, matches
from .tables import accounts, players, rooms

router = APIRouter(prefix="/api")
engine = lru_cache(maxsize=1)(database_engine)
bearer = HTTPBearer(auto_error=False)


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def normalize(name: str) -> str:
    return unicodedata.normalize("NFKC", name).casefold()


def session(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not auth or len(auth.credentials) != 43:
        raise HTTPException(401, "unauthorized")
    return digest(auth.credentials)


def owner(db, identity, *, lock=True):
    query = select(accounts).where(accounts.c.session_hash == identity)
    account = db.execute(query.with_for_update() if lock else query).first()
    if not account:
        raise HTTPException(401, "unauthorized")
    return account


def new_credentials(issue_code=True):
    return s.Credentials(session=secrets.token_urlsafe(32),
                         recovery=secrets.token_urlsafe(32) if issue_code else None)


@router.post("/register", status_code=201)
def register(body: s.Register, pool: Engine = Depends(engine)) -> s.Credentials:
    keys = new_credentials()
    password = hash_password(body.password)
    try:
        with pool.begin() as db:
            db.execute(accounts.insert().values(
                id=uuid4().hex, username=body.username, name_key=normalize(body.username),
                password_hash=password, session_hash=digest(keys.session),
                recovery_hash=digest(keys.recovery)))
    except IntegrityError:
        raise HTTPException(409, "username_taken") from None
    return keys


@router.post("/login")
def login(body: s.Login, pool: Engine = Depends(engine)) -> s.Credentials:
    with pool.begin() as db:
        user = db.execute(select(accounts).where(
            accounts.c.name_key == normalize(body.username)).with_for_update()).first()
        if not matches(body.password, user.password_hash if user else None):
            raise HTTPException(401, "invalid_credentials")
        keys = new_credentials(user.recovery_hash is None)
        db.execute(accounts.update().where(accounts.c.id == user.id).values(
            session_hash=digest(keys.session),
            recovery_hash=digest(keys.recovery) if keys.recovery else user.recovery_hash))
        return keys


@router.get("/account")
def account(identity=Depends(session), pool: Engine = Depends(engine)) -> s.Account:
    with pool.begin() as db:
        user = owner(db, identity)
        memberships = db.execute(select(
            players.c.room_id, rooms.c.code, players.c.nickname, rooms.c.start_date
        ).join(rooms, rooms.c.id == players.c.room_id).where(
            players.c.account_id == user.id, players.c.expelled_at.is_(None)).order_by(rooms.c.start_date, rooms.c.code))
        return s.Account(username=user.username, rooms=list(memberships.mappings()),
                         needs_password=user.password_hash is None)


@router.post("/logout", status_code=204)
def logout(identity=Depends(session), pool: Engine = Depends(engine)):
    with pool.begin() as db:
        user = owner(db, identity)
        db.execute(accounts.update().where(accounts.c.id == user.id).values(session_hash=None))


@router.post("/recovery-code")
def replace_code(body: s.Verify, identity=Depends(session), pool: Engine = Depends(engine)) -> s.RecoveryCode:
    with pool.begin() as db:
        user = owner(db, identity)
        if not matches(body.password, user.password_hash):
            raise HTTPException(401, "invalid_credentials")
        code = secrets.token_urlsafe(32)
        db.execute(accounts.update().where(accounts.c.id == user.id).values(recovery_hash=digest(code)))
        return s.RecoveryCode(recovery=code)


def change_password(db, user, password):
    keys = new_credentials()
    db.execute(accounts.update().where(accounts.c.id == user.id).values(
        password_hash=hash_password(password), session_hash=digest(keys.session),
        recovery_hash=digest(keys.recovery)))
    return keys


@router.post("/recover")
def recover(body: s.Recover, pool: Engine = Depends(engine)) -> s.Credentials:
    with pool.begin() as db:
        user = db.execute(select(accounts).where(
            accounts.c.name_key == normalize(body.username),
            accounts.c.recovery_hash == digest(body.code)).with_for_update()).first()
        if not user:
            raise HTTPException(401, "invalid_code")
        return change_password(db, user, body.password)


@router.post("/setup-password")
def setup_password(body: s.NewPassword, identity=Depends(session),
                   pool: Engine = Depends(engine)) -> s.Credentials:
    # Only an existing authenticated P1 session can bootstrap a passwordless account.
    with pool.begin() as db:
        user = owner(db, identity)
        if user.password_hash is not None:
            raise HTTPException(403, "forbidden")
        return change_password(db, user, body.password)


def room_session(identity=Depends(session), x_room_id: str = Header(pattern="^[a-f0-9]{32}$")):
    return identity, x_room_id


def authenticate(db, identity):
    token, room_id = identity
    # Lock the room before accounts, including when revoking another member's session.
    room = db.execute(select(rooms).where(rooms.c.id == room_id).with_for_update()).first()
    user = owner(db, token)
    player = room and db.execute(select(players).where(
        players.c.room_id == room.id, players.c.account_id == user.id, players.c.expelled_at.is_(None))).first()
    if not player:
        raise HTTPException(403, "forbidden")
    return room, player


@contextmanager
def read_snapshot(pool):
    # Keep authorization and visibility in the same PostgreSQL snapshot, without blocking writers.
    with pool.connect() as db:
        if db.dialect.name == "postgresql":
            db = db.execution_options(isolation_level="REPEATABLE READ", postgresql_readonly=True)
        yield db


def authenticate_read(db, identity):
    token, room_id = identity
    row = db.execute(select(rooms, players.c.id.label("viewer_id"), players.c.role.label("viewer_role"))
        .select_from(accounts.outerjoin(rooms, rooms.c.id == room_id).outerjoin(players,
            (players.c.room_id == rooms.c.id) & (players.c.account_id == accounts.c.id) & players.c.expelled_at.is_(None)))
        .where(accounts.c.session_hash == token)).first()
    if row is None:
        raise HTTPException(401, "unauthorized")
    if row.viewer_id is None:
        raise HTTPException(403, "forbidden")
    return row, SimpleNamespace(id=row.viewer_id, role=row.viewer_role)
