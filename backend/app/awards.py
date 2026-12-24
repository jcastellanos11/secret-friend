"""Room-level aggregates and competition ranking for the immutable final snapshot."""
from collections import Counter, defaultdict
from fractions import Fraction

from sqlalchemy import String, case, cast, func, select, tuple_, union_all

from .schemas import AwardNomination, Standing
from .tables import compensation_missions, evidence, gallery_reactions, meeting_photos, missions, notes, reports, score_events, second_reviews

AWARD_BONUS = 5


def count_when(condition):
    return func.count(case((condition, 1)))


def blocked(room, kind, ref, subject=None):
    query = select(reports.c.id).where(reports.c.room_id == room.id, reports.c.kind == kind,
                                      reports.c.ref == ref, reports.c.action.is_distinct_from("dismiss"))
    if subject is not None:
        query = query.where(reports.c.subject == subject)
    return query.exists()


def ordinary_totals(db, room):
    from .scoring import cutoff

    m = missions.c
    review = second_reviews.c
    valid = m.status != "protected"
    photo = (func.coalesce(func.length(evidence.c.jpeg), 0) > 0) & ~blocked(room, "photo", m.id)
    complete = photo & m.status.in_(("rated", "auto_rated"))
    manual = photo & (m.status == "rated")
    missed = select(score_events.c.event).where(
        score_events.c.room_id == room.id, score_events.c.player_id == m.giver,
        score_events.c.event == "missed_rating:" + m.id).exists()
    rejected = m.status == "rejected"
    rejection_day = case((rejected, case(
        *[(m.resolved_at < cutoff(room, day), day) for day in range(1, room.days + 1)],
        else_=m.day)))
    definitive = case((review.rating.is_not(None), func.floor((m.rating + review.rating + 1) / 2)), else_=m.rating)
    return db.execute(select(m.giver, m.day, rejection_day.label("rejection_day"),
        count_when(valid).label("offers"), count_when(~valid).label("protected"),
        count_when(m.submitted_at.is_not(None) & ~photo).label("unavailable"),
        count_when(valid & m.catalog_id.is_(None)).label("custom"),
        count_when(rejected).label("rejected"),
        count_when(valid & (m.submitted_at.is_(None) | photo)).label("opportunities"),
        count_when(complete).label("completed"),
        count_when(valid & (m.status == "expired") & m.was_accepted).label("unfinished"),
        count_when(photo & missed).label("missed"),
        count_when(manual).label("ratings"),
        func.sum(case((manual, m.rating), else_=0)).label("given_sum"),
        func.sum(case((manual, definitive), else_=0)).label("received_sum"),
        count_when(photo & review.id.is_not(None)).label("review_requests"),
    ).select_from(missions.outerjoin(evidence).outerjoin(second_reviews))
      .where(m.room_id == room.id).group_by(m.giver, m.day, rejection_day)).mappings()


def reaction_metrics(db, room, active, reveal):
    # The gallery already owns the eligibility rules and opaque compensation photo IDs.
    from .moderation import compensation_gallery_id, meetings, published, published_compensation
    from .tables import assignments

    photo_rows = published(room, room.days).with_only_columns(evidence.c.photo_id, assignments.c.recipient)
    meeting_rows = meetings(room).with_only_columns(meeting_photos.c.id, meeting_photos.c.uploader).where(
        meeting_photos.c.created_at < reveal)
    owners = dict(db.execute(union_all(photo_rows, meeting_rows)).all())
    owners.update((compensation_gallery_id(row.id), row.player_id) for row in db.execute(published_compensation(room, room.days)))
    if not owners:
        return {}
    r = gallery_reactions.c
    eligible = select(r.photo_id, r.author_id, r.reaction).where(
        r.room_id == room.id, r.author_id.in_(active), r.photo_id.in_(owners),
        tuple_(r.photo_id, r.author_id).not_in(list(owners.items()))).cte()
    r = eligible.c
    popular = select(r.photo_id.label("subject"), r.reaction, func.count().label("total")).where(
        r.reaction.in_(("laugh", "heart"))).group_by(r.photo_id, r.reaction)
    sick = select(r.author_id.label("subject"), r.reaction, func.count().label("total")).where(
        r.reaction == "sick").group_by(r.author_id, r.reaction)
    metrics = defaultdict(Counter)
    for subject, kind, total in db.execute(union_all(popular, sick)):
        metrics[kind][subject if kind == "sick" else owners[subject]] += total
    return metrics


def nominate(rows, category, values, *, joke=False, lowest=False):
    last = None
    for position, (player, value) in enumerate(sorted(values.items(), key=lambda item: item[1], reverse=not lowest), 1):
        if value != last:
            rank = position
            last = value
        if rank > 4:
            break
        won = rank == 1
        rows[player].award_results.append(AwardNomination(category=category, kind="joke" if joke else "positive",
            rank=rank, metric=float(value), winner=won, points=AWARD_BONUS if won and not joke else 0))
        if won:
            rows[player].awards.append(category)


def standings(db, room, active, relationships, pairs, ballots, assignment_slots, reveal):
    original = {p.giver: p.recipient for p in relationships}
    incoming = {recipient: giver for giver, recipient in pairs.items()}
    rows = {p: Standing(player=p, recipient=pairs.get(p), rank=0, score=0) for p in active}
    daily = defaultdict(Counter)
    rejected_by_day = Counter()
    given, received = defaultdict(Counter), defaultdict(Counter)
    for record in ordinary_totals(db, room):
        giver, day = record["giver"], record["day"]
        recipient = original[giver]
        numbers = {key: int(value) for key, value in record.items() if key not in {"giver", "day", "rejection_day"}}
        daily[giver, day].update(numbers)
        given[giver].update(numbers)
        received[recipient].update(numbers)
        rejected_by_day[giver, record["rejection_day"]] += record["rejected"]

    note_days = {(giver, day): valid for giver, day, valid in db.execute(select(
        notes.c.giver, notes.c.day, (~blocked(room, "note", cast(notes.c.day, String), notes.c.giver)).label("valid")
    ).where(notes.c.room_id == room.id))}
    note_counts = Counter(giver for (giver, _), valid in note_days.items() if valid)
    comp_completed, comp_given, comp_ratings, comp_sum = Counter(), Counter(), Counter(), Counter()
    c = compensation_missions.c
    for player, reviewer, total, manual, rating_sum in db.execute(select(c.player_id, c.reviewer, func.count(),
        count_when(c.status == "rated"), func.sum(case((c.status == "rated", c.rating), else_=0)))
        .where(c.room_id == room.id, func.length(c.jpeg) > 0, c.status.in_(("rated", "auto_rated")),
               ~blocked(room, "photo", c.id)).group_by(c.player_id, c.reviewer)):
        comp_completed[player] += total
        comp_given[reviewer] += manual
        comp_ratings[player] += manual
        comp_sum[player] += rating_sum

    missed_counts = dict(db.execute(select(score_events.c.player_id, func.count()).where(
        score_events.c.room_id == room.id, score_events.c.event.startswith("missed_rating:")
    ).group_by(score_events.c.player_id)).all())
    favorite = Counter(vote.favorite for vote in ballots if vote.favorite in active)
    activity, commitment, shortages = {}, {}, {}
    from .scoring import MAX_DAILY_ASSIGNMENTS, MAX_REJECTED
    for player, row in rows.items():
        sent, got = given[player], received[player]
        row.notes = note_counts[player]
        row.assigned = sent["offers"]
        row.completed = got["completed"] + comp_completed[player]
        row.declined = got["rejected"]
        row.rejected_by_friend = sent["rejected"]
        row.unfinished = got["unfinished"]
        row.missed = missed_counts.get(player, 0)
        row.favorites = favorite[player]
        ratings = got["ratings"] + comp_ratings[player]
        if ratings:
            row.mean_rating = (got["received_sum"] + comp_sum[player]) / ratings
        activity[player] = row.notes + row.assigned + row.completed + sent["ratings"] + comp_given[player]
        source = incoming.get(player)
        applicable = fulfilled = 0
        for day in range(1, room.days + 1):
            out, inc = daily[player, day], daily[source, day]
            if source:
                missing_note = (source, day) not in note_days
                missing_missions = (max(0, MAX_DAILY_ASSIGNMENTS - inc["offers"] - inc["protected"])
                                    if rejected_by_day[source, day] < MAX_REJECTED else 0)
                shortages[player] = shortages.get(player, 0) + missing_note + missing_missions
            if day == 1:
                continue
            # An empty or suspended incoming match creates no completion duties.
            due = min(assignment_slots, inc["opportunities"])
            if player not in pairs and not due:
                continue
            applicable += 1
            outgoing_done = player not in pairs or (
                (player, day) in note_days and out["offers"] + out["protected"] > 0 and out["missed"] == 0)
            if outgoing_done and inc["completed"] >= due:
                fulfilled += 1
        row.committed_days = fulfilled
        if applicable and applicable == fulfilled and activity[player]:
            commitment[player] = fulfilled

    reactions = reaction_metrics(db, room, active, reveal)
    averages = {p: Fraction(given[p]["given_sum"], given[p]["ratings"]) for p in active if given[p]["ratings"] >= 3}
    brave = {p: received[p]["completed"] for p in incoming if received[p]["completed"]
             and not received[p]["rejected"] and received[p]["completed"] == received[p]["opportunities"]}
    for category, metrics in (
        ("committed", commitment), ("favorite", favorite), ("joker", reactions.get("laugh", {})),
        ("loved", reactions.get("heart", {})), ("generous", averages),
        ("abandoned", shortages if any(row.notes or row.assigned for row in rows.values()) else {}),
        ("custom_creative", {p: given[p]["custom"] for p in active}), ("brave", brave),
    ):
        nominate(rows, category, {p: value for p, value in metrics.items() if p in active and value > 0})

    if room.teasing:
        excused_notes = {giver for (giver, _), valid in note_days.items() if not valid}
        ghost = {p: activity[p] for p in (pairs.keys() & incoming.keys()) - excused_notes
                 if received[p]["opportunities"] and not (
                     received[p]["protected"] or received[p]["unavailable"]
                     or given[p]["protected"] or given[p]["unavailable"])}
        dry = {p: rows[p].notes for p in pairs.keys() - excused_notes}
        for category, values in (("ghost", ghost), ("dry", dry)):
            if len(set(values.values())) > 1:
                nominate(rows, category, values, joke=True, lowest=True)
        for category, values in (
            ("chicken", {p: received[p]["rejected"] for p in active}),
            ("salty", {p: received[p]["review_requests"] for p in active}), ("puker", reactions.get("sick", {})),
        ):
            nominate(rows, category, {p: value for p, value in values.items() if value > 0}, joke=True)
        nominate(rows, "cruel", averages, joke=True, lowest=True)
    return rows
