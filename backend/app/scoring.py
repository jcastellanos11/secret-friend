"""All writes and settlement run inside the existing room row lock."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .awards import standings
from . import compensation
from .notifications import notify, notify_players
from .second_reviews import settle_reviews
from .tables import (bonus_missions, assignments, compensation_missions, evidence, finals, gallery_comments, gallery_reactions,
                     meeting_photos, missions, players, reports, score_events, settlements, votes)

NOTE = ASSIGN = 1
AUTO_RATING = 3
MISSED_RATING = -2
MISSION_WINDOW = timedelta(hours=12)
MISSED_ASSIGNMENT = -3
NO_MISSION = 5
TRIPLE_DECLINE = -5
MAX_COMPLETED = MAX_REJECTED = 3
MAX_DAILY_ASSIGNMENTS = 3
MAX_ATTEMPTS = 8
PENDING = {"offered", "accepted", "submitted"}


def cutoff(room, day):
    final = day == room.days
    date = room.start_date + timedelta(days=day - 1 if final else day)
    local = datetime.combine(date, room.vote_time if final else time.min, ZoneInfo(room.timezone))
    return local.astimezone(timezone.utc)


def score_row(room, player, day, event, amount, now):
    return dict(room_id=room.id, player_id=player, day=day, event=event, amount=amount, created_at=now)


def score(db, room, player, day, event, amount, now):
    db.execute(score_events.insert().values(score_row(room, player, day, event, amount, now)))


def total(db, room, player):
    return db.scalar(select(func.sum(score_events.c.amount)).where(
        score_events.c.room_id == room.id, score_events.c.player_id == player)) or 0


def utc(value):
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def day_start(room, day):
    return datetime.combine(room.start_date + timedelta(days=day - 1), time.min,
                            ZoneInfo(room.timezone)).astimezone(timezone.utc)


def natural_deadline(mission):
    return utc(mission.submitted_at if mission.status == "submitted" else mission.created_at) + MISSION_WINDOW


def completion_deadline(room, mission):
    return min(utc(mission.created_at) + MISSION_WINDOW, cutoff(room, room.days))


def mission_deadline(room, mission):
    if mission.status == "submitted":
        return min(natural_deadline(mission), cutoff(room, room.days))
    return completion_deadline(room, mission)


def on_day(room, day, timestamp, fallback_day):
    return day_start(room, day) <= utc(timestamp) < cutoff(room, day) if timestamp else day == fallback_day


def declines(room, day, missions):
    return sum(m.status == "rejected" and on_day(room, day, m.resolved_at, m.day) for m in missions)


def completions(room, day, missions):
    return sum(m.status in ("submitted", "rated", "auto_rated")
               and on_day(room, day, m.submitted_at, m.day) for m in missions)


def occupied_slots(today):
    return sum(m.status not in ("rejected", "protected") for m in today)


def auto_rate(db, room, m, recipient, now, penalize=False):
    db.execute(missions.update().where(missions.c.id == m.id).values(
        status="auto_rated", rating=AUTO_RATING, rated_at=now, resolved_at=now))
    score(db, room, recipient, m.day, "rate:" + m.id, AUTO_RATING, now)
    notify(db, room.id, recipient, "mission_auto_rated", m.id, now)
    if penalize:
        score(db, room, m.giver, m.day, "missed_rating:" + m.id, MISSED_RATING, now)


def settle_missions(db, room, now):
    pending = db.execute(select(missions, assignments.c.recipient).join(assignments).where(
        missions.c.room_id == room.id, missions.c.status.in_(PENDING), ~assignments.c.suspended))
    blocked = None
    for mission in pending:
        deadline = mission_deadline(room, mission)
        if now < deadline:
            continue
        if mission.status == "submitted":
            if blocked is None:
                blocked = set(db.scalars(select(reports.c.ref).where(
                    reports.c.room_id == room.id, reports.c.kind == "photo", reports.c.action.is_(None))))
            auto_rate(db, room, mission, mission.recipient, deadline,
                      penalize=mission.id not in blocked and deadline == natural_deadline(mission))
        else:
            db.execute(missions.update().where(missions.c.id == mission.id).values(
                status="expired", resolved_at=deadline))


def settle_day(db, room, day, now, governed):
    pairs = db.execute(select(assignments).where(assignments.c.room_id == room.id)).all()
    attempts = db.execute(select(missions.c.giver, missions.c.status).where(
        missions.c.room_id == room.id, missions.c.day == day)).all()
    assigned = {m.giver for m in attempts}
    valid = {m.giver for m in attempts if m.status != "protected"}
    excused_givers = set()
    if governed and day == room.days and compensation.final_checkpoint(room) == day_start(room, day):
        # Preserve the short-final-day scoring waiver independently of assignment eligibility.
        full_batches = select(compensation_missions.c.player_id).where(
            compensation_missions.c.room_id == room.id, compensation_missions.c.source_day == day
        ).group_by(compensation_missions.c.player_id).having(func.count() == compensation.OPPORTUNITIES)
        short_day_givers = select(assignments.c.giver).where(
            assignments.c.room_id == room.id, assignments.c.recipient.in_(full_batches))
        excused_givers.update(db.scalars(short_day_givers))
    events = []
    for pair in pairs:
        if pair.suspended or pair.giver in valid:
            continue
        if not governed:
            events.append(score_row(room, pair.recipient, day, "no_mission", NO_MISSION, now))
        if pair.giver not in assigned and pair.giver not in excused_givers:
            events.append(score_row(room, pair.giver, day, "missed_assignment", MISSED_ASSIGNMENT, now))
    if events:
        db.execute(score_events.insert().values(events))
    if governed and day < room.days:
        compensation.generate(db, room, day, day + 1, cutoff(room, day))
    db.execute(settlements.insert().values(room_id=room.id, day=day, settled_at=now))


def advance(db, room, now):
    """Settle elapsed mission deadlines and local days under the room lock."""
    if not room.drawn_at or now < day_start(room, 1):
        return 0
    compensation.settle(db, room, now, table=bonus_missions)
    settle_missions(db, room, now)
    settle_reviews(db, room, now)
    last = db.scalar(select(func.max(settlements.c.day)).where(settlements.c.room_id == room.id)) or 0
    if last < room.days and now < cutoff(room, last + 1) and now < compensation.final_checkpoint(room):
        compensation.settle(db, room, now)
        return last + 1
    activates = compensation.activation(db)
    if last < room.days and day_start(room, room.days) >= activates and now >= compensation.final_checkpoint(room):
        compensation.generate(db, room, room.days, room.days, compensation.final_checkpoint(room))
    for day in range(last + 1, room.days + 1):
        if now < cutoff(room, day):
            compensation.settle(db, room, now)
            return day
        settle_day(db, room, day, now, governed=day_start(room, day) >= activates)
    compensation.settle(db, room, now)
    if now >= reveal_time(room) and not finalized(db, room):
        finalize(db, room, now)
    if now >= expires(room):
        for table in (gallery_reactions, gallery_comments):
            db.execute(table.delete().where(table.c.room_id == room.id))
        db.execute(evidence.delete().where(evidence.c.mission_id.in_(
            select(missions.c.id).where(missions.c.room_id == room.id))))
        db.execute(meeting_photos.delete().where(meeting_photos.c.room_id == room.id))
        db.execute(compensation_missions.update().where(
            compensation_missions.c.room_id == room.id, compensation_missions.c.jpeg.is_not(None)
        ).values(jpeg=None, thumbnail=None, image_version=None))
        db.execute(bonus_missions.update().where(bonus_missions.c.room_id == room.id,
            bonus_missions.c.jpeg.is_not(None)).values(jpeg=None, thumbnail=None, image_version=None))
    return 0


def reveal_time(room):
    date = room.start_date + timedelta(days=room.days - 1)
    return datetime.combine(date, room.reveal_time, ZoneInfo(room.timezone)).astimezone(timezone.utc)


def voting_close(room):
    if room.vote_close_time is None:
        return reveal_time(room)
    date = room.start_date + timedelta(days=room.days - 1)
    return datetime.combine(date, room.vote_close_time, ZoneInfo(room.timezone)).astimezone(timezone.utc)


def upload_until(room):
    return datetime.combine(room.start_date + timedelta(days=room.days), time.min,
                            ZoneInfo(room.timezone)).astimezone(timezone.utc)


def expires(room):
    return reveal_time(room) + timedelta(days=30)


def active_ids(db, room):
    return set(db.scalars(select(players.c.id).where(
        players.c.room_id == room.id, players.c.expelled_at.is_(None))))


def finalized(db, room):
    return db.scalar(select(finals.c.room_id).where(finals.c.room_id == room.id)) is not None


def finalize(db, room, now):
    # The room lock serializes ballots, daily settlement and the unique final snapshot.
    active = active_ids(db, room)
    relationships = db.execute(select(assignments).where(assignments.c.room_id == room.id)).all()
    pairs = {p.giver: p.recipient for p in relationships
             if not p.suspended and p.giver in active and p.recipient in active}
    ballots = db.execute(select(votes).where(
        votes.c.room_id == room.id, votes.c.voter.in_(active))).all()
    reveal = reveal_time(room)
    identity_events = []
    for ballot in ballots:
        if ballot.guess and pairs.get(ballot.guess) == ballot.voter:
            bonus = 2 * room.days
            identity_events.extend((score_row(room, ballot.voter, room.days, "solver", bonus, reveal),
                                    score_row(room, ballot.guess, room.days, "discovered", -bonus, reveal)))
    if identity_events:
        db.execute(score_events.insert().values(identity_events))
    rows = standings(db, room, active, relationships, pairs, ballots, MAX_COMPLETED, reveal)
    bonuses = [score_row(room, row.player, room.days, "award:" + award.category, award.points, reveal)
               for row in rows.values() for award in row.award_results if award.points]
    if bonuses:
        insert = sqlite_insert if db.dialect.name == "sqlite" else postgres_insert
        db.execute(insert(score_events).values(bonuses).on_conflict_do_nothing(
            index_elements=["room_id", "player_id", "day", "event"]))
    for player, total in db.execute(select(score_events.c.player_id, func.sum(score_events.c.amount)).where(
        score_events.c.room_id == room.id, score_events.c.player_id.in_(active)
    ).group_by(score_events.c.player_id)):
        rows[player].score = total
    results = []
    for row in sorted(rows.values(), key=lambda row: (-row.score, row.player)):
        row.rank = results[-1]["rank"] if results and results[-1]["score"] == row.score else len(results) + 1
        results.append(row.model_dump())
    db.execute(finals.insert().values(room_id=room.id, standings=results, settled_at=now))
    notify_players(db, room.id, active, "final_reveal", "final", now)
