"""Recognition only. Calculate once from the room's eligible activity at reveal."""
from collections import defaultdict
from statistics import mean

from sqlalchemy import select

from .schemas import Standing
from .second_reviews import definitive_rating
from .tables import compensation_missions, evidence, missions, notes, reports, score_events, second_reviews


def recognize(rows, senders, receivers, solvers, discovered, teasing, protected, incomplete_days):
    def award(name, winners):
        for player in winners:
            rows[player].awards.append(name)

    def best(name, candidates, key, *, playful=False):
        values = {p: key(rows[p]) for p in candidates}
        if not values or (playful and len(set(values.values())) == 1):
            return
        top = max(values.values())
        award(name, [p for p, value in values.items() if value == top])

    best("golden", rows, lambda r: r.score)
    best("favorite", [p for p in rows if rows[p].favorites], lambda r: r.favorites)
    finishers = [p for p in receivers if rows[p].completed]
    best("brave", finishers, lambda r: (-r.declined, r.completed))
    best("committed", [p for p in senders if rows[p].committed_days], lambda r: r.committed_days)
    award("disguise", senders - discovered)
    best("coolest", finishers, lambda r: r.completed)
    best("creative", [p for p in receivers if rows[p].mean_rating is not None], lambda r: r.mean_rating)
    best("sweetest", [p for p in senders if rows[p].notes], lambda r: r.notes)
    award("solver", solvers)
    if not teasing:
        return
    award("busted", discovered)
    # Compare the entire eligible field before checking thresholds. A lone
    # nonzero count among zeroes is a winner, not an all-player tie.
    for name, field, candidates in [
        ("ghost", "notes", senders - protected["notes"]),
        ("lazy", "completed", receivers - protected["completed"]),
        ("sleepy", "assigned", senders - protected["assigned"]),
    ]:
        if len({getattr(rows[p], field) for p in candidates}) > 1:
            best(name, candidates & incomplete_days[name], lambda r: -getattr(r, field))
    best("chicken", receivers, lambda r: r.declined, playful=True)
    best("procrastinator", receivers, lambda r: r.unfinished, playful=True)
    best("judge", senders, lambda r: r.missed, playful=True)
    best("too_far", senders, lambda r: r.rejected_by_friend, playful=True)


def standings(db, room, scores, relationships, pairs, ballots, solvers, max_completed):
    # Historical statistics survive suspension. Only active pairs compete for role awards.
    original = {p.giver: p.recipient for p in relationships}
    rows = {p: Standing(player=p, recipient=pairs.get(p), rank=0, score=score)
            for p, score in scores.items()}
    for vote in ballots:
        if vote.favorite in rows:
            rows[vote.favorite].favorites += 1
    blocked = {(r.kind, r.subject, r.ref) for r in db.execute(select(reports).where(
        reports.c.room_id == room.id, reports.c.action.is_distinct_from("dismiss")))}
    protected = defaultdict(set)
    note_days, sent_days, manual = defaultdict(set), defaultdict(set), defaultdict(list)
    for giver, day in db.execute(select(notes.c.giver, notes.c.day).where(notes.c.room_id == room.id)):
        if ("note", giver, str(day)) in blocked:
            protected["notes"].add(giver)
        else:
            note_days[giver].add(day)
    attempts = (select(missions, evidence.c.mission_id, second_reviews.c.rating.label("review_rating"))
                .outerjoin(evidence).outerjoin(second_reviews)).where(
        missions.c.room_id == room.id)
    for m in db.execute(attempts):
        giver = m.giver
        recipient = original[giver]
        if m.status == "protected":
            protected["assigned"].add(giver)
            protected["completed"].add(recipient)
            continue
        if giver in rows:
            rows[giver].assigned += 1
            sent_days[giver].add(m.day)
            rows[giver].rejected_by_friend += int(m.status == "rejected")
        if recipient not in rows:
            continue
        r = rows[recipient]
        if ("photo", recipient, m.id) in blocked or (m.submitted_at and not m.mission_id):
            protected["completed"].add(recipient)
            continue
        if m.status == "rejected":
            r.declined += 1
        elif m.status == "expired" and m.was_accepted and giver in pairs:
            r.unfinished += 1
        elif m.status in ("rated", "auto_rated"):
            r.completed += 1
            if m.status == "rated":
                manual[recipient].append(definitive_rating(m.rating, m.review_rating))
    bonus_missions = db.execute(select(compensation_missions.c.id, compensation_missions.c.player_id,
        compensation_missions.c.status, compensation_missions.c.rating).where(
        compensation_missions.c.room_id == room.id, compensation_missions.c.jpeg.is_not(None),
        compensation_missions.c.status.in_(["rated", "auto_rated"])))
    for mission in bonus_missions:
        p = mission.player_id
        if p not in rows or ("photo", p, mission.id) in blocked:
            continue
        rows[p].completed += 1
        if mission.status == "rated":
            manual[p].append(mission.rating)
    for p, r in rows.items():
        r.notes = len(note_days[p])
        r.committed_days = len(note_days[p] & sent_days[p])
        if manual[p]:
            r.mean_rating = mean(manual[p])
    for p in db.scalars(select(score_events.c.player_id).where(
            score_events.c.room_id == room.id, score_events.c.event.startswith("missed_rating:"))):
        if p in rows:
            rows[p].missed += 1
    incomplete = {
        "ghost": {p for p in rows if rows[p].notes < room.days},
        "lazy": {p for p in rows if rows[p].completed < room.days * max_completed},
        "sleepy": {p for p in rows if len(sent_days[p]) < room.days},
    }
    discovered = {p for p, recipient in pairs.items() if recipient in solvers}
    recognize(rows, set(pairs), set(pairs.values()), solvers, discovered, room.teasing, protected, incomplete)
    return [r.model_dump() for r in sorted(rows.values(), key=lambda r: (-r.score, r.player))]
