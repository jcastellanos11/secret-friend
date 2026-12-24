"""Private voting and deadline-gated final views."""
from datetime import datetime, timedelta
from time import monotonic
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import Engine, func, select
from starlette.concurrency import run_in_threadpool

from . import schemas as s, scoring
from .auth import authenticate, authenticate_read, engine, read_snapshot, room_session
from .clock import utc_now
from .photos import read_image
from .notifications import notify
from .tables import assignments, final_notes, finals, meeting_photos, players, reports, rooms, votes

router = APIRouter(prefix="/api")
FINAL_NOTE_LIMIT = 50


def final_day(room, now):
    return scoring.day_start(room, room.days) <= now < scoring.upload_until(room)


def notes_sent(db, room, me):
    return db.scalar(select(func.max(final_notes.c.slot)).where(
        final_notes.c.room_id == room.id, final_notes.c.sender == me.id)) or 0


def can_guess(db, room, me):
    return bool(db.scalar(select(assignments.c.giver).where(
        assignments.c.room_id == room.id, assignments.c.recipient == me.id,
        ~assignments.c.suspended)))


def final_view(db, room, me, now):
    if now < scoring.day_start(room, room.days):
        return None
    reveal = scoring.reveal_time(room)
    closes = scoring.voting_close(room)
    can_send = final_day(room, now)
    result = s.Finale(
        reveal=reveal, voting_closes=closes, upload_until=scoring.upload_until(room),
        expires=scoring.expires(room), voting=now < closes,
        can_guess=now < reveal and can_guess(db, room, me),
        can_upload=scoring.cutoff(room, room.days) <= now < scoring.upload_until(room),
        album_open=now < scoring.expires(room), can_send_notes=can_send,
        notes_sent=notes_sent(db, room, me) if can_send else 0, note_limit=FINAL_NOTE_LIMIT)
    if now < reveal:
        own = db.execute(select(votes).where(
            votes.c.room_id == room.id, votes.c.voter == me.id)).first()
        if own:
            active = scoring.active_ids(db, room)
            result.ballot = s.Ballot(
                guess=own.guess if result.can_guess and own.guess in active else None,
                favorite=own.favorite if own.favorite in active else None)
    else:
        # A later expulsion must not re-expose a removed participant or their match.
        snapshot = db.execute(select(finals.c.standings, finals.c.published_at)
                              .where(finals.c.room_id == room.id)).one()
        result.published = snapshot.published_at is not None
        active = scoring.active_ids(db, room)
        result.standings = []
        for item in snapshot.standings:
            if item["player"] not in active:
                continue
            row = s.Standing(**item)
            if row.recipient not in active:
                row.recipient = None
            prior = result.standings
            row.rank = prior[-1].rank if prior and prior[-1].score == row.score else len(prior) + 1
            prior.append(row)
    return result


@router.post("/finale-publish", status_code=204)
def publish_finale(identity=Depends(room_session), now: datetime = Depends(utc_now),
                   pool: Engine = Depends(engine)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        if me.role != "host":
            raise HTTPException(403, "forbidden")
        if now < scoring.reveal_time(room) or not scoring.finalized(db, room):
            raise HTTPException(409, "ceremonyNotReady")
        db.execute(finals.update().where(finals.c.room_id == room.id, finals.c.published_at.is_(None))
                   .values(published_at=now))


@router.post("/vote", status_code=204)
def vote(body: s.Ballot, identity=Depends(room_session), now: datetime = Depends(utc_now),
         pool: Engine = Depends(engine)):
    started = monotonic()
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        now += timedelta(seconds=monotonic() - started)
        scoring.advance(db, room, now)
        if (room.drawn_at and scoring.day_start(room, room.days) <= now < scoring.voting_close(room)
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


@router.post("/finale-schedule", status_code=204)
def schedule(body: s.FinaleSchedule, identity=Depends(room_session), now: datetime = Depends(utc_now),
             pool: Engine = Depends(engine)):
    started = monotonic()
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        if me.role != "host":
            raise HTTPException(403, "forbidden")
        now += timedelta(seconds=monotonic() - started)
        old_close = scoring.voting_close(room)
        old_reveal = scoring.reveal_time(room)
        if now >= old_reveal or scoring.finalized(db, room):
            raise HTTPException(409, "finaleScheduleLocked")
        new_close = body.vote_close_time or room.vote_close_time or room.reveal_time
        zone = ZoneInfo(room.timezone)
        date = scoring.day_start(room, room.days).astimezone(zone).date()

        def as_utc(value):
            instant = datetime.combine(date, value, zone).astimezone(old_close.tzinfo)
            if instant.astimezone(zone).replace(tzinfo=None) != datetime.combine(date, value):
                raise HTTPException(422, "finaleScheduleInvalid")
            return instant

        closes, reveal = as_utc(new_close), as_utc(body.reveal_time)
        if closes != old_close and (now >= old_close or now >= closes):
            raise HTTPException(409, "voteClosed")
        if closes <= scoring.day_start(room, room.days) or reveal <= max(now, closes, scoring.cutoff(room, room.days)):
            raise HTTPException(422, "finaleScheduleInvalid")
        db.execute(rooms.update().where(rooms.c.id == room.id)
                   .values(vote_close_time=new_close, reveal_time=body.reveal_time))


@router.post("/final-notes", status_code=204)
def send_final_note(body: s.FinalNoteInput, identity=Depends(room_session), now: datetime = Depends(utc_now),
                    pool: Engine = Depends(engine)):
    started = monotonic()
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        now += timedelta(seconds=monotonic() - started)
        if not room.drawn_at or not final_day(room, now):
            raise HTTPException(409, "finalNotesClosed")
        recipient = db.scalar(select(players.c.id).where(players.c.room_id == room.id,
            players.c.id == body.recipient, players.c.id != me.id, players.c.expelled_at.is_(None)))
        if recipient is None:
            raise HTTPException(422, "invalid")
        slot = notes_sent(db, room, me) + 1
        if slot > FINAL_NOTE_LIMIT:
            raise HTTPException(409, "finalNotesLimit")
        note_id = uuid4().hex
        db.execute(final_notes.insert().values(id=note_id, room_id=room.id, sender=me.id,
            recipient=recipient, slot=slot, body=body.body, sweet=body.sweet, created_at=now))
        notify(db, room.id, recipient, "final_note_received", note_id, now)


def visible_final_notes(room):
    blocked = select(reports.c.ref).where(reports.c.room_id == room.id, reports.c.kind == "final_note",
                                          reports.c.action.is_distinct_from("dismiss"))
    return select(final_notes.c.id, final_notes.c.body, final_notes.c.sweet).where(
        final_notes.c.room_id == room.id, final_notes.c.id.not_in(blocked))


@router.get("/final-notes")
def final_note_page(offset: int = Query(0, ge=0), limit: int = Query(14, ge=0, le=14),
                    identity=Depends(room_session), pool: Engine = Depends(engine)) -> s.FinalNotePage:
    with read_snapshot(pool) as db:
        room, me = authenticate_read(db, identity)
        rows = db.execute(visible_final_notes(room).where(final_notes.c.recipient == me.id)
            .order_by(final_notes.c.created_at, final_notes.c.id).offset(offset).limit(limit + 1)).mappings().all()
        return s.FinalNotePage(notes=[s.FinalNote(**row) for row in rows[:limit]], has_more=len(rows) > limit)


@router.get("/final-notes/sent")
def sent_final_notes(identity=Depends(room_session), pool: Engine = Depends(engine)) -> list[s.FinalNote]:
    with read_snapshot(pool) as db:
        room, me = authenticate_read(db, identity)
        rows = db.execute(visible_final_notes(room).where(final_notes.c.sender == me.id)
            .order_by(final_notes.c.slot.desc()).limit(FINAL_NOTE_LIMIT)).mappings()
        return [s.FinalNote(**row) for row in rows]


def check_meeting(pool, identity, now, jpeg=None):
    started = monotonic()
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        now += timedelta(seconds=monotonic() - started)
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
