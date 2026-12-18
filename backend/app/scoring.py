"""All writes and settlement run inside the existing room row lock."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from .tables import assignments, missions, score_events, settlements

NOTE = ASSIGN = 1
AUTO_RATING = 3
MISSED_RATING = -5
MISSED_ASSIGNMENT = -3
NO_MISSION = 5
TRIPLE_DECLINE = -5
MAX_COMPLETED = MAX_REJECTED = 3
MAX_ATTEMPTS = 8
PENDING = {"offered", "accepted", "submitted"}


def cutoff(room, day):
    final = day == room.days
    date = room.start_date + timedelta(days=day - 1 if final else day)
    local = datetime.combine(date, room.vote_time if final else time.min, ZoneInfo(room.timezone))
    return local.astimezone(timezone.utc)


def score(db, room, player, day, event, amount, now):
    db.execute(score_events.insert().values(
        room_id=room.id, player_id=player, day=day, event=event, amount=amount, created_at=now))


def total(db, room, player):
    return db.scalar(select(func.sum(score_events.c.amount)).where(
        score_events.c.room_id == room.id, score_events.c.player_id == player)) or 0


def can_offer(attempts):
    return (len(attempts) < MAX_ATTEMPTS
            and not any(m.status in PENDING for m in attempts)
            and sum(m.status == "rated" for m in attempts) < MAX_COMPLETED
            and sum(m.status == "rejected" for m in attempts) < MAX_REJECTED)


def settle_day(db, room, day, now):
    pairs = db.execute(select(assignments).where(assignments.c.room_id == room.id)).all()
    attempts = db.execute(select(missions).where(
        missions.c.room_id == room.id, missions.c.day == day)).all()
    for pair in pairs:
        sent = [m for m in attempts if m.giver == pair.giver]
        if not any(m.status != "protected" for m in sent):
            score(db, room, pair.recipient, day, "no_mission", NO_MISSION, now)
            # A protected cancellation alone does not establish sender responsibility.
            if not sent:
                score(db, room, pair.giver, day, "missed_assignment", MISSED_ASSIGNMENT, now)
        for m in sent:
            update = missions.update().where(missions.c.id == m.id)
            if m.status == "submitted":
                db.execute(update.values(status="auto_rated", rating=AUTO_RATING, rated_at=now))
                score(db, room, pair.recipient, day, "rate:" + m.id, AUTO_RATING, now)
                score(db, room, pair.giver, day, "missed_rating:" + m.id, MISSED_RATING, now)
            elif m.status in ("offered", "accepted"):
                db.execute(update.values(status="expired"))
    db.execute(settlements.insert().values(room_id=room.id, day=day, settled_at=now))


def advance(db, room, now):
    """Settle every elapsed local day once. Return zero outside the activity window."""
    if not room.drawn_at or now.astimezone(ZoneInfo(room.timezone)).date() < room.start_date:
        return 0
    last = db.scalar(select(func.max(settlements.c.day)).where(settlements.c.room_id == room.id)) or 0
    for day in range(last + 1, room.days + 1):
        if now < cutoff(room, day):
            return day
        settle_day(db, room, day, now)
    return 0
