from datetime import datetime
import secrets
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError

from . import schemas as s
from .auth import authenticate, engine, normalize, owner, room_session, session
from .game import play_view
from .clock import utc_now
from .tables import assignments, players, rooms

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

router = APIRouter(prefix="/api")


def draw(ids: list[str]) -> list[str]:
    if len(ids) < 2 or len(set(ids)) != len(ids):
        raise ValueError("distinct players required")
    rng = secrets.SystemRandom()
    result = ids.copy()
    while True:
        rng.shuffle(result)
        if all(a != b for a, b in zip(ids, result)):
            return result


def started(room, now):
    return now.astimezone(ZoneInfo(room.timezone)).date() >= room.start_date


def settings(room):
    return s.Settings.model_validate(room, from_attributes=True)


def join_problem(db, room, now):
    if room.drawn_at or started(room, now):
        return "closed"
    count = db.scalar(select(func.count()).select_from(players).where(players.c.room_id == room.id))
    return "full" if count >= room.capacity else None


def ensure_open(db, room, now):
    if not room:
        raise HTTPException(404, "invalid_invite")
    if reason := join_problem(db, room, now):
        raise HTTPException(409, reason)


def add_player(db, account_id, room_id, profile, role):
    name = normalize(profile.nickname)
    if db.scalar(select(players.c.id).where(players.c.room_id == room_id, players.c.name_key == name)):
        raise HTTPException(409, "taken")
    db.execute(players.insert().values(
        id=uuid4().hex, account_id=account_id, room_id=room_id, role=role, nickname=profile.nickname,
        name_key=name, avatar=profile.avatar, wishlist=profile.wishlist,
        # Inert placeholders for P1's non-null columns. Only accounts authenticate.
        session_hash=secrets.token_hex(32), recovery_hash=secrets.token_hex(32),
    ))
    return s.RoomRef(room_id=room_id)


def invitation(value):
    # Old long invitation links remain usable.
    return rooms.c.code == value.upper() if len(value) == 6 else rooms.c.invite == value


@router.post("/rooms", status_code=201)
def create(body: s.Create, identity=Depends(session), now: datetime = Depends(utc_now),
           pool: Engine = Depends(engine)) -> s.RoomRef:
    if started(body.settings, now):
        raise HTTPException(422, "future")
    room_id = uuid4().hex
    with pool.begin() as db:
        user = owner(db, identity)
        for _ in range(5):
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
            try:
                with db.begin_nested():
                    db.execute(rooms.insert().values(id=room_id, code=code, invite=secrets.token_urlsafe(32),
                                                     **body.settings.model_dump()))
                break
            except IntegrityError:
                if not db.scalar(select(rooms.c.id).where(rooms.c.code == code)):
                    raise
        else:
            raise HTTPException(503, "unavailable")
        return add_player(db, user.id, room_id, body, "host")


@router.post("/preview")
def preview(body: s.Invitation, now: datetime = Depends(utc_now), pool: Engine = Depends(engine)) -> s.Preview:
    with pool.connect() as db:
        room = db.execute(select(rooms).where(invitation(body.invite))).first()
        if not room:
            raise HTTPException(404, "invalid_invite")
        return s.Preview(**settings(room).model_dump(), code=room.code, can_join=not join_problem(db, room, now))


@router.post("/join", status_code=201)
def join(body: s.Join, identity=Depends(session), now: datetime = Depends(utc_now),
         pool: Engine = Depends(engine)) -> s.RoomRef:
    with pool.begin() as db:
        room = db.execute(select(rooms).where(invitation(body.invite)).with_for_update()).first()
        user = owner(db, identity)
        ensure_open(db, room, now)
        if db.scalar(select(players.c.id).where(players.c.room_id == room.id,
                                                players.c.account_id == user.id)):
            raise HTTPException(409, "already_joined")
        return add_player(db, user.id, room.id, body, "player")


@router.get("/me")
def dashboard(identity=Depends(room_session), now: datetime = Depends(utc_now),
              pool: Engine = Depends(engine), include_gallery: bool = True) -> s.Dashboard:
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        members = db.execute(select(players.c.id, players.c.nickname, players.c.avatar, players.c.role)
                             .where(players.c.room_id == room.id, players.c.expelled_at.is_(None)).order_by(players.c.nickname))
        state = "scheduled" if room.drawn_at else "lobby"
        recipient = play = None
        if room.drawn_at and started(room, now):
            links = db.execute(select(assignments.c.giver, assignments.c.recipient, assignments.c.suspended,
                players.c.nickname, players.c.avatar, players.c.wishlist)
                .join(players, (players.c.id == assignments.c.recipient) & (players.c.room_id == room.id))
                .where(assignments.c.room_id == room.id,
                       (assignments.c.giver == me.id) | (assignments.c.recipient == me.id))).all()
            incoming = next((row for row in links if row.recipient == me.id), None)
            outgoing = next((row for row in links if row.giver == me.id), None)
            play = play_view(db, room, me, now, incoming, outgoing, include_gallery=include_gallery)
            state = "active" if play.day else "ended"
            if outgoing and not outgoing.suspended:
                recipient = dict(nickname=outgoing.nickname, avatar=outgoing.avatar, wishlist=outgoing.wishlist)
        return s.Dashboard(
            settings=settings(room), play=play, state=state, me=me.id, wishlist=me.wishlist,
            members=list(members.mappings()), recipient=recipient,
            invite=room.code if me.role == "host" else None,
        )


def require_lobby(room, now):
    if room.drawn_at or started(room, now):
        raise HTTPException(409, "closed")


@router.post("/nominate", status_code=204)
def nominate(body: s.PlayerTarget, identity=Depends(room_session), now: datetime = Depends(utc_now),
             pool: Engine = Depends(engine)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        require_lobby(room, now)
        target = players.c.id == body.player_id
        same_room = players.c.room_id == room.id
        if me.role != "host" or not db.scalar(select(players.c.id).where(
                same_room, target, players.c.role == "player")):
            raise HTTPException(403, "forbidden")
        db.execute(players.update().where(same_room, players.c.role.in_(["nominee", "moderator"]))
                   .values(role="player"))
        db.execute(players.update().where(same_room, target).values(role="nominee"))


@router.post("/accept", status_code=204)
def accept(identity=Depends(room_session), now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        require_lobby(room, now)
        if me.role != "nominee":
            raise HTTPException(403, "forbidden")
        db.execute(players.update().where(players.c.id == me.id).values(role="moderator"))


@router.post("/nickname", status_code=204)
def nickname(body: s.DisplayName, identity=Depends(room_session), pool: Engine = Depends(engine)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        name = normalize(body.nickname)
        if db.scalar(select(players.c.id).where(
                players.c.room_id == room.id, players.c.name_key == name, players.c.id != me.id)):
            raise HTTPException(409, "taken")
        db.execute(players.update().where(players.c.id == me.id).values(
            nickname=body.nickname, name_key=name))


@router.post("/avatar", status_code=204)
def avatar(body: s.Avatar, identity=Depends(room_session), pool: Engine = Depends(engine)):
    with pool.begin() as db:
        _, me = authenticate(db, identity)
        db.execute(players.update().where(players.c.id == me.id).values(avatar=body.avatar))


@router.post("/wishlist", status_code=204)
def wishlist(body: s.Wishlist, identity=Depends(room_session), pool: Engine = Depends(engine)):
    with pool.begin() as db:
        _, me = authenticate(db, identity)
        db.execute(players.update().where(players.c.id == me.id).values(wishlist=body.wishlist))


@router.post("/draw", status_code=204)
def initialize(identity=Depends(room_session), now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        require_lobby(room, now)
        if me.role != "host":
            raise HTTPException(403, "forbidden")
        members = db.execute(select(players.c.id, players.c.role).where(players.c.room_id == room.id)).all()
        if not 4 <= len(members) <= room.capacity or not any(p.role == "moderator" for p in members):
            raise HTTPException(409, "not_ready")
        ids = [p.id for p in members]
        db.execute(assignments.insert(), [
            dict(room_id=room.id, giver=a, recipient=b) for a, b in zip(ids, draw(ids))
        ])
        db.execute(rooms.update().where(rooms.c.id == room.id).values(drawn_at=now))
