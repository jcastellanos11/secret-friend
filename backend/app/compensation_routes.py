"""Upload evidence and evaluate system-assigned compensation missions."""
from datetime import datetime, timedelta
from secrets import choice
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import Engine, or_, select
from starlette.concurrency import run_in_threadpool

from . import compensation, schemas as s, scoring
from .auth import authenticate_read, engine, read_snapshot, room_session
from .clock import utc_now
from .game import turn
from .moderation import image
from .notifications import notify
from .photos import EvidenceImages, read_evidence
from .tables import compensation_missions as items

router = APIRouter(prefix="/api")


def submit_photo(item_id, pool, identity, now, images=None, *, replacing=False, table=items):
    items = table
    bonus = table.name == "bonus_missions"
    started = monotonic()
    with turn(pool, identity, now) as (db, room, me, day):
        status = "submitted" if replacing else "offered"
        item = db.execute(select(items.c.id, items.c.day, items.c.player_id, items.c.review_deadline,
            *([items.c.completion_deadline, items.c.reviewer] if bonus else [])).where(
            items.c.id == item_id, items.c.room_id == room.id, items.c.player_id == me.id,
            *([] if bonus else [items.c.day == day]), items.c.status == status)).first()
        if not item:
            raise HTTPException(404, "not_found")
        if bonus and now + timedelta(seconds=monotonic() - started) >= scoring.utc(item.completion_deadline):
            raise HTTPException(409, "replacement_closed" if replacing else "mission_blocked")
        if replacing:
            deadline = min(scoring.utc(item.completion_deadline) if bonus else scoring.cutoff(room, day),
                           scoring.utc(item.review_deadline))
            if now + timedelta(seconds=monotonic() - started) >= deadline:
                raise HTTPException(409, "replacement_closed")
            if not db.scalar(select(items.c.id).where(items.c.id == item.id, items.c.jpeg.is_not(None),
                             items.c.id.not_in(compensation.pending_reports(room.id)))):
                raise HTTPException(409, "mission_blocked")
            if images is not None:
                # Rotate the review reference so an evaluation of the old photo cannot score the replacement.
                db.execute(items.update().where(items.c.id == item.id).values(jpeg=images.jpeg,
                    thumbnail=images.thumbnail, image_version=uuid4().hex, review_id=uuid4().hex))
            return
        if images is None:
            return
        reviewers = ([item.reviewer] if item.reviewer in scoring.active_ids(db, room) else []) if bonus else sorted(scoring.active_ids(db, room) - {me.id})
        review_id = uuid4().hex if reviewers else None
        reviewer = choice(reviewers) if reviewers else None
        db.execute(items.update().where(items.c.id == item.id).values(
            **({"submitted_at": now} if bonus else {}),
            status="submitted", jpeg=images.jpeg, thumbnail=images.thumbnail, image_version=uuid4().hex,
            reviewer=item.reviewer if bonus else reviewer, review_id=review_id,
            review_deadline=min(now + compensation.REVIEW_WINDOW, scoring.cutoff(room, room.days))))
        if reviewer:
            notify(db, room.id, reviewer, "bonus_review" if bonus else "compensation_review", review_id, now)
        else:
            compensation.resolve(db, room, item, scoring.AUTO_RATING, now, automatic=True, table=table)


async def read_compensation_photo(item_id: s.MissionId, request: Request, identity=Depends(room_session),
                                  now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    await run_in_threadpool(submit_photo, item_id, pool, identity, now)
    return await read_evidence(request)


@router.post("/compensation-evidence/{item_id}", status_code=204)
def upload(item_id: s.MissionId, images: EvidenceImages = Depends(read_compensation_photo),
           identity=Depends(room_session), now: datetime = Depends(utc_now, use_cache=False),
           pool: Engine = Depends(engine)):
    submit_photo(item_id, pool, identity, now, images)


async def read_replacement(item_id: s.MissionId, request: Request, identity=Depends(room_session),
                           now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    await run_in_threadpool(submit_photo, item_id, pool, identity, now, replacing=True)
    return await read_evidence(request)


@router.post("/compensation-evidence/{item_id}/replace", status_code=204)
def replace_photo(item_id: s.MissionId, images: EvidenceImages = Depends(read_replacement), identity=Depends(room_session),
                  now: datetime = Depends(utc_now, use_cache=False), pool: Engine = Depends(engine)):
    submit_photo(item_id, pool, identity, now, images, replacing=True)


@router.get("/compensation-evidence/{photo_id}")
def photo(photo_id: s.MissionId, identity=Depends(room_session), now: datetime = Depends(utc_now),
          pool: Engine = Depends(engine)):
    return private_photo(photo_id, identity, now, pool)


def private_photo(photo_id, identity, now, pool, table=items):
    items = table
    with read_snapshot(pool) as db:
        room, me = authenticate_read(db, identity)
        if now >= scoring.expires(room):
            raise HTTPException(404, "not_found")
        review = compensation.reviewer_item(room.id, me.id, now, table).where(items.c.review_id == photo_id)
        mine = (items.c.player_id == me.id) & (items.c.id == photo_id)
        if table.name == "bonus_missions":
            mine = mine | ((items.c.reviewer == me.id) & (items.c.id == photo_id))
        data = db.scalar(select(items.c.jpeg).where(items.c.room_id == room.id,
            items.c.id.not_in(compensation.pending_reports(room.id)),
            or_(mine, items.c.id.in_(review.with_only_columns(items.c.id)))))
    return image(data)


@router.post("/compensation-evaluate", status_code=204)
def evaluate(body: s.Rating, identity=Depends(room_session), now: datetime = Depends(utc_now),
             pool: Engine = Depends(engine)):
    evaluate_photo(body, identity, now, pool)


def evaluate_photo(body, identity, now, pool, table=items):
    items = table
    with turn(pool, identity, now) as (db, room, me, _):
        item = db.execute(compensation.reviewer_item(room.id, me.id, now, table)
            .where(items.c.review_id == body.id)
            .with_only_columns(items.c.id, items.c.player_id, items.c.day)).first()
        if not item:
            raise HTTPException(404, "not_found")
        compensation.resolve(db, room, item, body.rating, now, table=table)
