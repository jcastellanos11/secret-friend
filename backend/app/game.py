"""Private daily play. authenticate() holds the room lock through commit."""
from contextlib import contextmanager
from datetime import datetime, timedelta
import re
import secrets
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import Engine, String, cast, func, literal, select
from starlette.concurrency import run_in_threadpool

from . import compensation, schemas as s, scoring
from .auth import authenticate, authenticate_read, engine, read_snapshot, room_session
from .clock import utc_now
from .catalog import CATALOG
from .photos import EvidenceImages, read_evidence, revision
from .notifications import notify, notify_recipient
from .finale import final_view, visible_final_notes
from .second_reviews import REVIEW_WINDOW, definitive_rating, review_rows
from .tables import bonus_missions, accounts, assignments, evidence, final_notes, missions, notes, players, reports, second_reviews
from .tables import compensation_missions as compensation_items
from .moderation import gallery, image, remove_photo_interactions, review, visible_photos

router = APIRouter(prefix="/api")
def mission_list(db, room, giver):
    return db.execute(select(missions).where(
        missions.c.room_id == room.id, missions.c.giver == giver
    ).order_by(missions.c.day, missions.c.attempt)).all()


def options(sent):
    used = {m.catalog_id for m in sent if m.catalog_id}
    return {k: v for k, v in CATALOG.items() if k not in used} or CATALOG


def visible(room, rows, photos, now, *, can_replace=False):
    result = []
    for m in reversed(rows):
        photo_revision = revision(photos.get(m.id))
        replace_until = None
        if can_replace and m.status == "submitted" and photo_revision:
            deadline = scoring.completion_deadline(room, m)
            if now < deadline:
                replace_until = deadline
        result.append(s.Mission(id=m.id, day=m.day, status=m.status, rating=m.rating,
            deadline=scoring.mission_deadline(room, m) if m.status in scoring.PENDING else None,
            prompt={} if m.status == "protected" else m.prompt, replace_until=replace_until,
            photo_revision=photo_revision))
    return result


def suspended(db, room, giver):
    return db.scalar(select(assignments.c.suspended).where(
        assignments.c.room_id == room.id, assignments.c.giver == giver))


def hidden_note(room):
    return select(reports.c.id).where(
        reports.c.room_id == room.id, reports.c.subject == notes.c.giver, reports.c.kind == "note",
        reports.c.ref == cast(notes.c.day, String), reports.c.action.is_distinct_from("dismiss")).exists()


def notes_view(db, room, me, incoming, day):
    hidden = hidden_note(room)
    rows = db.execute(select(notes.c.day, notes.c.body, notes.c.sweet, notes.c.giver, hidden.label("hidden"))
        .where(notes.c.room_id == room.id, notes.c.giver.in_([me.id, incoming])).order_by(notes.c.day.desc()))
    sent_note = False
    sent, received = [], []
    for row in rows:
        if row.giver == me.id and row.day == day:
            sent_note = True  # A hidden note still counts against the daily sending limit.
        if not row.hidden:
            (sent if row.giver == me.id else received).append(dict(day=row.day, body=row.body, sweet=row.sweet))
    return dict(sent_note=sent_note, sent_notes=sent, received_notes=received)


def second_review_view(db, room, me, inbox, day, now, photos, incoming_suspended):
    received = {m.id: m for m in inbox}
    rows = db.execute(select(second_reviews.c.mission_id, second_reviews.c.status, second_reviews.c.rating, second_reviews.c.deadline)
                      .where(second_reviews.c.mission_id.in_(received))).all() if received else []
    results = {r.mission_id: s.SecondReviewResult(
        status=r.status, rating=r.rating, definitive=definitive_rating(received[r.mission_id].rating, r.rating),
        deadline=scoring.utc(r.deadline) if r.status == "pending" else None)
        for r in rows}
    requests = {}
    pending = []
    if day:
        cutoff = scoring.cutoff(room, room.days)
        requests = {m.id: min(cutoff, scoring.utc(m.rated_at) + REVIEW_WINDOW) for m in inbox
                    if not incoming_suspended and m.status == "rated" and m.id in photos
                    and m.id not in results and m.rated_at
                    and now < scoring.utc(m.rated_at) + REVIEW_WINDOW}
        assigned = db.execute(review_rows(room.id).where(second_reviews.c.reviewer == me.id)
                             .order_by(second_reviews.c.deadline)).all()
        if assigned:
            names = {name for row in db.execute(select(players.c.nickname, accounts.c.username)
                    .select_from(players.join(accounts)).where(players.c.room_id == room.id)) for name in row}
            # Mask explicit mentions of room nicknames or usernames in custom prompts.
            pattern = re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True))), re.I)
            pending = [s.AnonymousReview(id=r.id, deadline=scoring.utc(r.deadline),
                       prompt={key: pattern.sub("•••", text) if key == "custom" else text
                               for key, text in r.prompt.items()}) for r in assigned]
    return dict(review_requests=requests, review_results=results, assigned_reviews=pending)


def compensation_view(db, room, me, day, now):
    items = compensation_items.c
    blocked = compensation.pending_reports(room.id)
    own = db.execute(select(items.id, items.day, items.prompt, items.status, items.rating,
                           items.review_id, items.review_deadline,
                           (items.jpeg.is_not(None) & items.id.not_in(blocked)).label("has_photo"))
                     .where(items.room_id == room.id, items.player_id == me.id, items.day <= (day or room.days))
                     .order_by(items.day.desc(), items.source_day, items.slot))
    missions = [s.CompensationMission(
        id=m.id, day=m.day, prompt=m.prompt, status=m.status, rating=m.rating, has_photo=m.has_photo,
        replace_until=scoring.cutoff(room, m.day) if m.status == "submitted" and m.day == day and m.has_photo else None,
        photo_revision=revision(m.review_id) if m.has_photo else None,
        deadline=scoring.cutoff(room, m.day) if m.status == "offered" else
            scoring.utc(m.review_deadline) if m.status == "submitted" and now < scoring.utc(m.review_deadline) else None) for m in own]
    reviews = db.execute(compensation.reviewer_item(room.id, me.id, now).with_only_columns(
        items.review_id, items.review_deadline, items.prompt).order_by(items.review_deadline))
    checkpoint = compensation.final_checkpoint(room)
    if day != room.days or now >= checkpoint or scoring.day_start(room, day) < compensation.activation(db):
        checkpoint = None
    return dict(compensation=missions, compensation_checkpoint=checkpoint,
                compensation_reviews=[s.AnonymousReview(id=r.review_id, deadline=scoring.utc(r.review_deadline),
                                                       prompt=r.prompt) for r in reviews])


def bonus_view(db, room, me, now):
    b = bonus_missions.c
    blocked = compensation.pending_reports(room.id)
    own = db.execute(select(b.id, b.day, b.prompt, b.status, b.rating, b.review_id, b.review_deadline, b.completion_deadline,
        (b.jpeg.is_not(None) & b.id.not_in(blocked)).label("has_photo")).where(b.room_id == room.id, b.player_id == me.id)
                     .order_by(b.created_at, b.id))
    missions = []
    for m in own:
        has_photo = m.has_photo
        deadline = scoring.utc(m.completion_deadline) if m.status == "offered" else (
            scoring.utc(m.review_deadline) if m.status == "submitted" else None)
        missions.append(s.CompensationMission(id=m.id, day=m.day, prompt=m.prompt, status=m.status,
            rating=m.rating, has_photo=has_photo, deadline=deadline,
            replace_until=min(scoring.utc(m.completion_deadline), scoring.utc(m.review_deadline))
                if m.status == "submitted" and has_photo and now < scoring.utc(m.completion_deadline) else None,
            photo_revision=revision(m.review_id) if has_photo else None))
    reviews = db.execute(compensation.reviewer_item(room.id, me.id, now, bonus_missions).with_only_columns(
        b.review_id, b.review_deadline, b.prompt))
    return dict(bonus=missions, bonus_reviews=[s.AnonymousReview(id=r.review_id, deadline=scoring.utc(r.review_deadline),
                prompt=r.prompt) for r in reviews], bonus_choices=CATALOG if me.role == "host" else {})


def assignment_block(room, day, sent, today, occupied, match_suspended) -> s.AssignmentBlock | None:
    if not day:
        return "day_closed"
    if match_suspended is not False:
        return "taskUnavailable"
    if scoring.declines(room, day, sent) >= scoring.MAX_REJECTED:
        return "missionRecipientRejectionLimit"
    if occupied >= scoring.MAX_DAILY_ASSIGNMENTS:
        return "missionAssignmentLimit"
    if len(today) >= scoring.MAX_ATTEMPTS:
        return "missionAttemptLimit"
    return None


def play_view(db, room, me, now, incoming_pair, outgoing_pair, *, include_gallery=True):
    day = scoring.advance(db, room, now)
    incoming = incoming_pair.giver if incoming_pair else None
    incoming_suspended = incoming_pair.suspended if incoming_pair else False
    rows = db.execute(select(missions).where(missions.c.room_id == room.id,
        missions.c.giver.in_([me.id, incoming])).order_by(missions.c.day, missions.c.attempt)).all()
    sent = [m for m in rows if m.giver == me.id]
    inbox = [m for m in rows if m.giver == incoming]
    today = [m for m in sent if m.day == day]
    submitted = {m.id for m in sent + inbox if m.submitted_at}
    photo_candidates = submitted | {m.id for m in inbox if m.status == "rated" and m.rated_at}
    photos = dict(db.execute(visible_photos(room).where(evidence.c.mission_id.in_(photo_candidates))
                            .with_only_columns(evidence.c.mission_id, evidence.c.photo_id)).all()) if photo_candidates else {}
    hidden = submitted - photos.keys()
    occupied = scoring.occupied_slots(today)
    blocked = assignment_block(room, day, sent, today, occupied,
                               outgoing_pair.suspended if outgoing_pair else None)
    choices = options(sent) if blocked is None else {}
    return s.Play(
        **second_review_view(db, room, me, inbox, day, now, photos, incoming_suspended),
        **compensation_view(db, room, me, day, now),
        **bonus_view(db, room, me, now),
        **notes_view(db, room, me, incoming, day),
        finale=final_view(db, room, me, now) if day in (0, room.days) else None,
        gallery=gallery(db, room, now) if include_gallery else [], cases=review(db, room, me), hidden_photos=sorted(hidden),
        warnings=list(db.scalars(select(reports.c.reason).where(
            reports.c.room_id == room.id, reports.c.subject == me.id, reports.c.action == "warn"))),
        day=day, cutoff=scoring.cutoff(room, day or room.days),
        score=scoring.total(db, room, me.id),
        sent=visible(room, sent, photos, now),
        received=visible(room, inbox, photos, now, can_replace=bool(day) and not incoming_suspended),
        mission_limits=s.MissionLimits(
            assigned=min(occupied, scoring.MAX_DAILY_ASSIGNMENTS),
            assignments=scoring.MAX_DAILY_ASSIGNMENTS,
            assignment_block=blocked,
            completions_left=max(0, scoring.MAX_COMPLETED - scoring.completions(room, day, inbox)) if day else 0,
            rejections_left=max(0, scoring.MAX_REJECTED - scoring.declines(room, day, inbox)) if day else 0),
        next_attempt=len(today) + 1 if blocked is None else None,
        choices=choices, suggestion=secrets.choice(list(choices)) if choices else None,
    )


@contextmanager
def turn(pool, identity, now, expected_day=None):
    error = HTTPException(409, "day_closed")
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        day = scoring.advance(db, room, now)
        if day and (expected_day is None or day == expected_day):
            try:
                with db.begin_nested():
                    yield db, room, me, day
                return
            except HTTPException as exc:
                error = exc
    # Commit deadline settlement even when a stale mutation is rejected.
    raise error


def received_note_collection(room, member_id):
    incoming = select(assignments.c.giver).where(
        assignments.c.room_id == room.id, assignments.c.recipient == member_id).scalar_subquery()
    ordinary = select(literal(None, String(32)).label("final_id"), notes.c.body, notes.c.sweet,
                      notes.c.day, notes.c.created_at).where(
        notes.c.room_id == room.id, notes.c.giver == incoming, ~hidden_note(room))
    finale = visible_final_notes(room).with_only_columns(
        final_notes.c.id.label("final_id"), final_notes.c.body, final_notes.c.sweet,
        literal(room.days).label("day"), final_notes.c.created_at
    ).where(final_notes.c.recipient == member_id)
    return ordinary.union_all(finale).subquery()


def received_note_order(inbox):
    return (inbox.c.day.desc(), inbox.c.final_id.is_not(None).desc(),
            inbox.c.created_at.desc(), inbox.c.final_id.desc())


@router.get("/received-notes")
def received_notes(page: int = Query(1, ge=1, le=1000), identity=Depends(room_session),
                   pool: Engine = Depends(engine)) -> s.ReceivedNotePage:
    with read_snapshot(pool) as db:
        room, me = authenticate_read(db, identity)
        inbox = received_note_collection(room, me.id)
        size = 14
        count = db.scalar(select(func.count()).select_from(inbox))
        pages = max(1, (count + size - 1) // size)
        page = min(page, pages)
        # Keep page 1 newest, including finale notes sent on the same day as ordinary notes.
        rows = db.execute(select(inbox.c.final_id, inbox.c.body, inbox.c.sweet, inbox.c.day)
            .order_by(*received_note_order(inbox))
            .offset((page - 1) * size).limit(size)).mappings()
        return s.ReceivedNotePage(notes=[s.ReceivedNote(**row) for row in rows], count=count, page=page, pages=pages)


@router.get("/received-notes/gifts")
def received_gifts(identity=Depends(room_session), pool: Engine = Depends(engine)) -> list[s.ReceivedGift]:
    with read_snapshot(pool) as db:
        room, me = authenticate_read(db, identity)
        inbox = received_note_collection(room, me.id)
        rows = db.execute(select(inbox.c.final_id, inbox.c.day, inbox.c.sweet)
                          .order_by(*received_note_order(inbox))).mappings()
        return [s.ReceivedGift(**row) for row in rows]


@router.post("/notes", status_code=204)
def send_note(body: s.Note, identity=Depends(room_session), now: datetime = Depends(utc_now),
              pool: Engine = Depends(engine)):
    with turn(pool, identity, now, body.day) as (db, room, me, day):
        if suspended(db, room, me.id):
            raise HTTPException(409, "mission_blocked")
        if db.scalar(select(notes.c.day).where(
                notes.c.room_id == room.id, notes.c.giver == me.id, notes.c.day == day)):
            raise HTTPException(409, "note_sent")
        db.execute(notes.insert().values(room_id=room.id, giver=me.id, created_at=now, **body.model_dump()))
        scoring.score(db, room, me.id, day, "note", scoring.NOTE, now)
        notify_recipient(db, room.id, me.id, "note_received", str(day), now)


@router.post("/missions", status_code=204)
def offer(body: s.Offer, identity=Depends(room_session), now: datetime = Depends(utc_now),
          pool: Engine = Depends(engine)):
    with turn(pool, identity, now, body.day) as (db, room, me, day):
        sent = mission_list(db, room, me.id)
        today = [m for m in sent if m.day == day]
        blocked = assignment_block(room, day, sent, today,
                                   scoring.occupied_slots(today), suspended(db, room, me.id))
        if blocked is not None:
            raise HTTPException(409, blocked)
        if body.attempt != len(today) + 1:
            raise HTTPException(409, "mission_blocked")
        if (body.catalog_id is None) == (body.custom is None):
            raise HTTPException(422, "invalid")
        prompt = {"custom": body.custom} if body.custom else options(sent).get(body.catalog_id)
        if not prompt:
            raise HTTPException(422, "invalid")
        mid = uuid4().hex
        db.execute(missions.insert().values(
            id=mid, room_id=room.id, giver=me.id, day=day, attempt=body.attempt,
            catalog_id=body.catalog_id, prompt=prompt, status="offered", created_at=now))
        scoring.score(db, room, me.id, day, "assign:" + mid, scoring.ASSIGN, now)
        notify_recipient(db, room.id, me.id, "mission_assigned", mid, now)


def private_mission(db, room, me, mid, role):
    m = db.execute(select(missions, assignments.c.recipient, assignments.c.suspended).join(assignments).where(
        missions.c.room_id == room.id, missions.c.id == mid)).first()
    if not m or me.id not in {
        "sender": (m.giver,), "receiver": (m.recipient,), "pair": (m.giver, m.recipient)
    }[role]:
        raise HTTPException(404, "not_found")
    return m


def require(m, *states):
    if m.status not in states:
        raise HTTPException(409, "mission_blocked")


@router.post("/decision", status_code=204)
def decide(body: s.Decision, identity=Depends(room_session), now: datetime = Depends(utc_now),
           pool: Engine = Depends(engine)):
    with turn(pool, identity, now) as (db, room, me, day):
        m = private_mission(db, room, me, body.id, "receiver")
        require(m, "offered", "accepted")
        if body.decision == "accept":
            require(m, "offered")
            state = "accepted"
        elif body.decision == "protect":
            state = "protected"
            scoring.score(db, room, m.giver, day, "reverse:" + m.id, -scoring.ASSIGN, now)
        else:
            state = "rejected"
            rejected = scoring.declines(room, day, mission_list(db, room, m.giver))
            if rejected >= scoring.MAX_REJECTED:
                raise HTTPException(409, "missionRejectionLimit")
            notify(db, room.id, m.giver, "mission_rejected", m.id, now)
            if rejected + 1 == scoring.MAX_REJECTED:
                for player, role in [(me.id, "received"), (m.giver, "sent")]:
                    scoring.score(db, room, player, day, "triple:" + role, scoring.TRIPLE_DECLINE, now)
        db.execute(missions.update().where(missions.c.id == m.id).values(
            status=state, was_accepted=m.was_accepted or state == "accepted",
            resolved_at=None if state == "accepted" else now))


@router.post("/rate", status_code=204)
def rate(body: s.EvidenceRating, identity=Depends(room_session), now: datetime = Depends(utc_now),
         pool: Engine = Depends(engine)):
    with turn(pool, identity, now) as (db, room, me, day):
        m = private_mission(db, room, me, body.id, "sender")
        require(m, "submitted")
        photo_id = db.scalar(visible_photos(room).where(missions.c.id == m.id).with_only_columns(evidence.c.photo_id))
        if not photo_id:
            raise HTTPException(409, "mission_blocked")
        if body.photo_revision != revision(photo_id):
            raise HTTPException(409, "photo_changed")
        db.execute(missions.update().where(missions.c.id == m.id).values(
            status="rated", rating=body.rating, rated_at=now, resolved_at=now))
        scoring.score(db, room, m.recipient, day, "rate:" + m.id, body.rating, now)
        notify(db, room.id, m.recipient, "mission_rated", m.id, now)


def check_upload(pool, identity, mid, now, images=None, *, replacing=False):
    started = monotonic()
    with turn(pool, identity, now) as (db, room, me, day):
        m = private_mission(db, room, me, mid, "receiver")
        if replacing:
            require(m, "submitted")
            if now + timedelta(seconds=monotonic() - started) >= scoring.completion_deadline(room, m):
                raise HTTPException(409, "replacement_closed")
            photo_id = db.scalar(visible_photos(room).where(missions.c.id == m.id)
                                 .with_only_columns(evidence.c.photo_id))
            if m.suspended or not photo_id:
                raise HTTPException(409, "mission_blocked")
            if images is not None:
                db.execute(evidence.update().where(evidence.c.mission_id == m.id)
                           .values(jpeg=images.jpeg, thumbnail=images.thumbnail,
                                   photo_id=uuid4().hex, image_version=uuid4().hex))
                remove_photo_interactions(db, room.id, photo_id)
            return
        require(m, "accepted")
        if scoring.completions(room, day, mission_list(db, room, m.giver)) >= scoring.MAX_COMPLETED:
            raise HTTPException(409, "missionCompletionLimit")
        if images is not None:
            db.execute(evidence.insert().values(mission_id=m.id, photo_id=uuid4().hex,
                jpeg=images.jpeg, thumbnail=images.thumbnail, image_version=uuid4().hex))
            db.execute(missions.update().where(missions.c.id == m.id).values(
                status="submitted", submitted_at=now))
            notify(db, room.id, m.giver, "mission_completed", m.id, now)


async def read_photo(mid: s.MissionId, request: Request, identity=Depends(room_session),
                 now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    await run_in_threadpool(check_upload, pool, identity, mid, now)
    return await read_evidence(request)


@router.post("/evidence/{mid}", status_code=204)
def upload(mid: s.MissionId, images: EvidenceImages = Depends(read_photo), identity=Depends(room_session),
           now: datetime = Depends(utc_now, use_cache=False), pool: Engine = Depends(engine)):
    # Read and decode outside the lock, then check the fresh time and state again.
    check_upload(pool, identity, mid, now, images)


async def read_replacement(mid: s.MissionId, request: Request, identity=Depends(room_session),
                           now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    await run_in_threadpool(check_upload, pool, identity, mid, now, replacing=True)
    return await read_evidence(request)


@router.post("/evidence/{mid}/replace", status_code=204)
def replace_photo(mid: s.MissionId, images: EvidenceImages = Depends(read_replacement), identity=Depends(room_session),
                  now: datetime = Depends(utc_now, use_cache=False), pool: Engine = Depends(engine)):
    check_upload(pool, identity, mid, now, images, replacing=True)


@router.get("/evidence/{mid}", response_class=Response)
def photo(mid: s.MissionId, now: datetime = Depends(utc_now), identity=Depends(room_session), pool: Engine = Depends(engine)):
    with read_snapshot(pool) as db:
        room, me = authenticate_read(db, identity)
        if now >= scoring.expires(room):
            raise HTTPException(404, "not_found")
        data = db.scalar(visible_photos(room).join(assignments).with_only_columns(evidence.c.jpeg).where(
            missions.c.id == mid, (missions.c.giver == me.id) | (assignments.c.recipient == me.id)))
    return image(data)
