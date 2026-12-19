"""Private voting and deadline-gated final views."""
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import Engine, select
from starlette.concurrency import run_in_threadpool

from . import schemas as s, scoring
from .auth import authenticate, engine, room_session
from .clock import utc_now
from .photos import read_image
from .tables import assignments, finals, meeting_photos, votes

router = APIRouter(prefix="/api")


def can_guess(db, room, me):
    return bool(db.scalar(select(assignments.c.giver).where(
        assignments.c.room_id == room.id, assignments.c.recipient == me.id,
        ~assignments.c.suspended)))


def final_view(db, room, me, now):
    if now < scoring.cutoff(room, room.days):
        return None
    active = scoring.active_ids(db, room)
    result = s.Finale(
        reveal=scoring.reveal_time(room), upload_until=scoring.upload_until(room),
        expires=scoring.expires(room), voting=now < scoring.reveal_time(room),
        can_guess=can_guess(db, room, me), can_upload=now < scoring.upload_until(room),
        album_open=now < scoring.expires(room))
    if result.voting:
        own = db.execute(select(votes).where(
            votes.c.room_id == room.id, votes.c.voter == me.id)).first()
        if own:
            result.ballot = s.Ballot(
                guess=own.guess if result.can_guess and own.guess in active else None,
                favorite=own.favorite if own.favorite in active else None)
    else:
        # A later expulsion must not re-expose a removed participant or their match.
        snapshot = db.scalar(select(finals.c.standings).where(finals.c.room_id == room.id))
        result.standings = []
        for item in snapshot:
            if item["player"] not in active:
                continue
            row = s.Standing(**item)
            if row.recipient not in active:
                row.recipient = None
            prior = result.standings
            row.rank = prior[-1].rank if prior and prior[-1].score == row.score else len(prior) + 1
            prior.append(row)
    return result


@router.post("/vote", status_code=204)
def vote(body: s.Ballot, identity=Depends(room_session), now: datetime = Depends(utc_now),
         pool: Engine = Depends(engine)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        scoring.advance(db, room, now)
        if (room.drawn_at and scoring.cutoff(room, room.days) <= now < scoring.reveal_time(room)
                and not scoring.finalized(db, room)):
            others = scoring.active_ids(db, room) - {me.id}
            if ((body.guess and (body.guess not in others or not can_guess(db, room, me)))
                    or (body.favorite and body.favorite not in others)):
                raise HTTPException(422, "invalid")
            changed = db.execute(votes.update().where(
                votes.c.room_id == room.id, votes.c.voter == me.id).values(**body.model_dump()))
            if not changed.rowcount:
                db.execute(votes.insert().values(room_id=room.id, voter=me.id, **body.model_dump()))
            return
    raise HTTPException(409, "voteClosed")


def check_meeting(pool, identity, now, jpeg=None):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        scoring.advance(db, room, now)
        if room.drawn_at and scoring.cutoff(room, room.days) <= now < scoring.upload_until(room):
            if jpeg is not None:
                db.execute(meeting_photos.insert().values(
                    id=uuid4().hex, room_id=room.id, uploader=me.id, jpeg=jpeg, created_at=now))
            return
    raise HTTPException(409, "meetingClosed")


async def read_meeting(request: Request, identity=Depends(room_session),
                       now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    await run_in_threadpool(check_meeting, pool, identity, now)
    return await read_image(request)


@router.post("/meeting", status_code=204)
def upload_meeting(jpeg: bytes = Depends(read_meeting), identity=Depends(room_session),
                   now: datetime = Depends(utc_now, use_cache=False), pool: Engine = Depends(engine)):
    check_meeting(pool, identity, now, jpeg)
