"""Upload evidence and evaluate system-assigned compensation missions."""
from datetime import datetime
from secrets import choice
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import Engine, select
from starlette.concurrency import run_in_threadpool

from . import compensation, schemas as s, scoring
from .auth import authenticate, engine, room_session
from .clock import utc_now
from .game import turn
from .moderation import image
from .notifications import notify
from .photos import read_image
from .tables import compensation_missions as items

router = APIRouter(prefix="/api")


def submit_photo(item_id, pool, identity, now, jpeg=None):
    with turn(pool, identity, now) as (db, room, me, day):
        item = db.execute(select(items.c.id, items.c.day, items.c.player_id).where(
            items.c.id == item_id, items.c.room_id == room.id, items.c.player_id == me.id,
            items.c.day == day, items.c.status == "offered")).first()
        if not item:
            raise HTTPException(404, "not_found")
        if jpeg is None:
            return
        reviewers = sorted(scoring.active_ids(db, room) - {me.id})
        review_id = uuid4().hex if reviewers else None
        reviewer = choice(reviewers) if reviewers else None
        db.execute(items.update().where(items.c.id == item.id).values(
            status="submitted", jpeg=jpeg, reviewer=reviewer, review_id=review_id,
            review_deadline=min(now + compensation.REVIEW_WINDOW, scoring.cutoff(room, room.days))))
        if reviewer:
            notify(db, room.id, reviewer, "compensation_review", review_id, now)
        else:
            compensation.resolve(db, room, item, scoring.AUTO_RATING, now, automatic=True)


async def read_compensation_photo(item_id: s.MissionId, request: Request, identity=Depends(room_session),
                                  now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    await run_in_threadpool(submit_photo, item_id, pool, identity, now)
    return await read_image(request)


@router.post("/compensation-evidence/{item_id}", status_code=204)
def upload(item_id: s.MissionId, jpeg: bytes = Depends(read_compensation_photo),
           identity=Depends(room_session), now: datetime = Depends(utc_now, use_cache=False),
           pool: Engine = Depends(engine)):
    submit_photo(item_id, pool, identity, now, jpeg)


@router.get("/compensation-evidence/{photo_id}")
def photo(photo_id: s.MissionId, identity=Depends(room_session), now: datetime = Depends(utc_now),
          pool: Engine = Depends(engine)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        scoring.advance(db, room, now)
        data = db.scalar(compensation.reviewer_item(room.id, me.id, now)
                         .where(items.c.review_id == photo_id).with_only_columns(items.c.jpeg))
        if data is None:
            data = db.scalar(select(items.c.jpeg).where(
                items.c.room_id == room.id, items.c.player_id == me.id, items.c.id == photo_id,
                items.c.id.not_in(compensation.pending_reports(room.id))))
    return image(data)


@router.post("/compensation-evaluate", status_code=204)
def evaluate(body: s.Rating, identity=Depends(room_session), now: datetime = Depends(utc_now),
             pool: Engine = Depends(engine)):
    with turn(pool, identity, now) as (db, room, me, _):
        item = db.execute(compensation.reviewer_item(room.id, me.id, now)
            .where(items.c.review_id == body.id)
            .with_only_columns(items.c.id, items.c.player_id, items.c.day)).first()
        if not item:
            raise HTTPException(404, "not_found")
        compensation.resolve(db, room, item, body.rating, now)
