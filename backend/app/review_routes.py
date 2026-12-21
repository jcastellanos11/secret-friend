"""Anonymous second-review operations and photo access."""
from datetime import datetime
from secrets import choice
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Engine, select

from . import schemas as s, scoring
from .auth import authenticate_read, engine, read_snapshot, room_session
from .clock import utc_now
from .game import private_mission, turn
from .moderation import image
from .notifications import notify
from .second_reviews import REVIEW_WINDOW, definitive_rating, review_rows, reviewable_missions
from .tables import evidence, missions, second_reviews

router = APIRouter(prefix="/api")


@router.post("/second-reviews/request", status_code=204)
def request_review(body: s.PhotoTarget, identity=Depends(room_session), now: datetime = Depends(utc_now),
                   pool: Engine = Depends(engine)):
    with turn(pool, identity, now) as (db, room, me, _):
        mission = private_mission(db, room, me, body.id, "receiver")
        if (mission.status != "rated" or not mission.rated_at
                or now >= scoring.utc(mission.rated_at) + REVIEW_WINDOW
                or not db.scalar(reviewable_missions(room.id).where(missions.c.id == mission.id))):
            raise HTTPException(409, "secondReviewUnavailable")
        if db.scalar(select(second_reviews.c.id).where(second_reviews.c.mission_id == mission.id)):
            raise HTTPException(409, "secondReviewAlreadyRequested")
        candidates = sorted(scoring.active_ids(db, room) - {mission.giver, mission.recipient})
        if not candidates:
            raise HTTPException(409, "secondReviewNoReviewer")
        reviewer, review_id = choice(candidates), uuid4().hex
        db.execute(second_reviews.insert().values(
            id=review_id, room_id=room.id, mission_id=mission.id, reviewer=reviewer, status="pending",
            deadline=min(now + REVIEW_WINDOW, scoring.cutoff(room, room.days))))
        notify(db, room.id, reviewer, "second_review_assigned", review_id, now)


def assigned_review(room, reviewer, review_id, now):
    return review_rows(room.id).where(
        second_reviews.c.id == review_id, second_reviews.c.reviewer == reviewer,
        second_reviews.c.deadline > now, missions.c.id.in_(reviewable_missions(room.id)))


@router.get("/second-reviews/{review_id}")
def review_evidence(review_id: s.MissionId, identity=Depends(room_session),
                    now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    with read_snapshot(pool) as db:
        room, me = authenticate_read(db, identity)
        if now >= scoring.expires(room):
            raise HTTPException(404, "not_found")
        eligible = assigned_review(room, me.id, review_id, now).with_only_columns(missions.c.id)
        data = db.scalar(select(evidence.c.jpeg).where(evidence.c.mission_id.in_(eligible)))
    return image(data)


@router.post("/second-reviews/evaluate", status_code=204)
def evaluate_review(body: s.Rating, identity=Depends(room_session), now: datetime = Depends(utc_now),
                    pool: Engine = Depends(engine)):
    with turn(pool, identity, now) as (db, room, me, day):
        review = db.execute(assigned_review(room, me.id, body.id, now)).first()
        if not review:
            raise HTTPException(404, "not_found")
        db.execute(second_reviews.update().where(second_reviews.c.id == review.id)
                   .values(status="completed", rating=body.rating))
        difference = definitive_rating(review.rating, body.rating) - review.rating
        if difference:
            scoring.score(db, room, review.recipient, day, "second_review:" + review.id, difference, now)
        notify(db, room.id, review.recipient, "second_review_resolved", review.id, now)
