"""Second-review state and eligibility. Call under the existing room lock."""
from datetime import timedelta

from sqlalchemy import select

from .notifications import notify
from .tables import assignments, evidence, missions, players, reports, second_reviews

REVIEW_WINDOW = timedelta(hours=12)


def definitive_rating(original, second):
    return (original + second + 1) // 2 if second is not None else original


def reviewable_missions(room_id):
    blocked = select(reports.c.ref).where(
        reports.c.room_id == room_id, reports.c.kind == "photo", reports.c.action.is_(None))
    return select(missions.c.id).select_from(missions.join(assignments).join(evidence)).where(
        missions.c.room_id == room_id, missions.c.status == "rated", ~assignments.c.suspended,
        missions.c.id.not_in(blocked))


def review_rows(room_id):
    return select(
        second_reviews.c.id, second_reviews.c.reviewer, second_reviews.c.deadline,
        missions.c.id.label("mission_id"), missions.c.day, missions.c.giver,
        missions.c.rating, missions.c.prompt, assignments.c.recipient,
    ).select_from(second_reviews.join(missions).join(assignments)).where(
        second_reviews.c.room_id == room_id, second_reviews.c.status == "pending")


def settle_reviews(db, room, now):
    active = select(players.c.id).where(players.c.room_id == room.id, players.c.expelled_at.is_(None))
    expired = review_rows(room.id).where(
        (second_reviews.c.deadline <= now) | ~second_reviews.c.reviewer.in_(active)
        | ~missions.c.id.in_(reviewable_missions(room.id)))
    for row in db.execute(expired).all():
        db.execute(second_reviews.update().where(second_reviews.c.id == row.id).values(status="expired"))
        notify(db, room.id, row.recipient, "second_review_resolved", row.id, now)
