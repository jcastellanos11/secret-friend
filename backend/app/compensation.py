"""Independent compensation missions. Mutations use the existing room lock."""
from datetime import timedelta
from secrets import SystemRandom
from uuid import uuid4

from sqlalchemy import func, select

from .catalog import CATALOG
from .notifications import notify, notify_players
from .tables import (assignments, compensation_batches, compensation_config,
                     compensation_missions as items, missions, players, reports)

OPPORTUNITIES = 3
REVIEW_WINDOW = timedelta(hours=12)


def activation(db):
    from .scoring import utc
    return utc(db.scalar(select(compensation_config.c.activated_at)))


def final_checkpoint(room):
    from .scoring import cutoff, day_start
    return max(day_start(room, room.days), cutoff(room, room.days) - timedelta(hours=6))


def shortfalls(db, room, source_day):
    counts = dict(db.execute(select(missions.c.giver, func.count()).where(
        missions.c.room_id == room.id, missions.c.day == source_day,
        missions.c.status != "protected").group_by(missions.c.giver)).all())
    pairs = db.execute(select(assignments.c.giver, assignments.c.recipient).where(
        assignments.c.room_id == room.id, ~assignments.c.suspended))
    return {player: max(0, OPPORTUNITIES - counts.get(giver, 0)) for giver, player in pairs}


def generate(db, room, source_day, target_day, now):
    batch = select(compensation_batches.c.room_id).where(
        compensation_batches.c.room_id == room.id, compensation_batches.c.source_day == source_day)
    if db.scalar(batch):
        return
    db.execute(compensation_batches.insert().values(room_id=room.id, source_day=source_day))
    random = SystemRandom()
    prompts = list(CATALOG.values())
    offers, recipients = [], []
    for player, missing in shortfalls(db, room, source_day).items():
        chosen = random.sample(prompts, missing) if len(prompts) >= missing else random.choices(prompts, k=missing)
        for slot, prompt in enumerate(chosen, start=1):
            offers.append(dict(id=uuid4().hex, room_id=room.id, source_day=source_day,
                player_id=player, slot=slot, day=target_day, prompt=prompt, status="offered"))
        if missing:
            recipients.append(player)
    if offers:
        db.execute(items.insert().values(offers))
        notify_players(db, room.id, recipients, "compensation_available", str(source_day), now)


def permits_ordinary_offer(db, room, giver, day, ordinary_attempts):
    if day != room.days:
        return True
    recipient = db.scalar(select(assignments.c.recipient).where(
        assignments.c.room_id == room.id, assignments.c.giver == giver))
    reserved = db.scalar(select(func.count()).select_from(items).where(
        items.c.room_id == room.id, items.c.player_id == recipient, items.c.source_day == day))
    return not reserved or reserved + sum(m.status != "protected" for m in ordinary_attempts) < OPPORTUNITIES


def pending_reports(room_id):
    return select(reports.c.ref).where(
        reports.c.room_id == room_id, reports.c.kind == "photo", reports.c.action.is_(None))


def reviewer_item(room_id, reviewer_id, now):
    return select(items).where(
        items.c.room_id == room_id, items.c.reviewer == reviewer_id, items.c.status == "submitted",
        items.c.review_deadline > now, items.c.jpeg.is_not(None), items.c.id.not_in(pending_reports(room_id)))


def resolve(db, room, item, rating, now, *, automatic=False):
    from .scoring import score
    # A status guard complements the room lock and immutable score-event key.
    changed = db.execute(items.update().where(items.c.id == item.id, items.c.status == "submitted")
                         .values(status="auto_rated" if automatic else "rated", rating=rating))
    if changed.rowcount:
        prefix = "compensation_auto:" if automatic else "compensation_rate:"
        score(db, room, item.player_id, item.day, prefix + item.id, rating, now)
        notify(db, room.id, item.player_id, "compensation_rated", item.id, now)


def settle(db, room, now):
    from .scoring import AUTO_RATING, cutoff, utc
    rows = db.execute(select(items.c.id, items.c.day, items.c.player_id,
                            items.c.status, items.c.review_deadline).where(
        items.c.room_id == room.id, items.c.status.in_(["offered", "submitted"]))).all()
    if not rows:
        return
    blocked = (set(db.scalars(pending_reports(room.id)))
               if any(item.status == "submitted" and now >= utc(item.review_deadline) for item in rows) else set())
    final_cutoff = cutoff(room, room.days)
    active = set(db.scalars(select(players.c.id).where(
        players.c.room_id == room.id, players.c.expelled_at.is_(None))))
    for item in rows:
        deadline = cutoff(room, item.day) if item.status == "offered" else utc(item.review_deadline)
        if item.player_id not in active or (now >= deadline and item.status == "offered"):
            db.execute(items.update().where(items.c.id == item.id).values(status="expired"))
        elif now >= deadline and item.id not in blocked:
            resolve(db, room, item, AUTO_RATING, deadline, automatic=True)
        elif now >= final_cutoff:
            db.execute(items.update().where(items.c.id == item.id).values(status="expired"))
