"""Room-only gallery and safety review. All changes use the gameplay room lock."""
from datetime import datetime
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import Engine, case, false, select

from . import compensation, schemas as s, scoring
from .auth import authenticate, engine, room_session
from .clock import utc_now
from .second_reviews import REVIEW_WINDOW, settle_reviews
from .tables import compensation_missions as compensation_items
from .tables import accounts, assignments, evidence, meeting_photos, missions, notes, players, reports, second_reviews, settlements

router = APIRouter(prefix="/api")


def visible_photos(room):
    pending = select(reports.c.ref).where(
        reports.c.room_id == room.id, reports.c.kind == "photo", reports.c.action.is_(None))
    return select(evidence.c.mission_id).select_from(evidence).join(missions).where(
        missions.c.room_id == room.id, evidence.c.mission_id.not_in(pending))


def photo_day(room):
    # A carried mission belongs to the gallery day on which its photo was submitted.
    return case(*[(missions.c.submitted_at < scoring.cutoff(room, day), day)
                  for day in range(1, room.days + 1)], else_=missions.c.day)


def published(room, me, now):
    reviews = select(second_reviews.c.mission_id).where(second_reviews.c.room_id == room.id)
    hidden_reviews = reviews.where((second_reviews.c.status == "pending") | (second_reviews.c.reviewer == me.id))
    # Delay attributed publication while a photo can still be sent for blind review.
    reviewable = ((missions.c.status == "rated") & missions.c.rated_at.is_not(None)
                  & (missions.c.rated_at > now - REVIEW_WINDOW)
                  & missions.c.id.not_in(reviews) & ~assignments.c.suspended)
    if now >= scoring.cutoff(room, room.days):
        reviewable = false()
    released = select(settlements.c.day).where(settlements.c.room_id == room.id)
    return (visible_photos(room).join(assignments).join(players, players.c.id == assignments.c.recipient)
            .where(photo_day(room).in_(released), missions.c.status.in_(["rated", "auto_rated"]),
                   missions.c.id.not_in(hidden_reviews), ~reviewable,
                   players.c.expelled_at.is_(None), evidence.c.photo_id.is_not(None)))


def meetings(room):
    pending = select(reports.c.ref).where(
        reports.c.room_id == room.id, reports.c.kind == "photo", reports.c.action.is_(None))
    return select(meeting_photos.c.id, meeting_photos.c.uploader, players.c.nickname, players.c.avatar
                  ).select_from(meeting_photos).join(players).where(
        meeting_photos.c.room_id == room.id, players.c.expelled_at.is_(None),
        meeting_photos.c.id.not_in(pending))


def gallery(db, room, me, now):
    query = published(room, me, now).with_only_columns(
        evidence.c.photo_id.label("id"), photo_day(room).label("day"), players.c.nickname, players.c.avatar
    ).order_by("day", evidence.c.photo_id)
    photos = list(db.execute(query).mappings())
    for p in db.execute(meetings(room).order_by(meeting_photos.c.id)):
        photos.append(dict(id=p.id, day=None, nickname=p.nickname, avatar=p.avatar))
    return photos


def queue(db, room, me):
    if me.role not in ("host", "moderator"):
        return []
    host = db.scalar(select(players.c.id).where(
        players.c.room_id == room.id, players.c.role == "host", players.c.expelled_at.is_(None)))
    pending = db.execute(select(reports).where(
        reports.c.room_id == room.id, reports.c.action.is_(None)).order_by(reports.c.created_at))
    return [case for case in pending
            if me.id not in (case.reporter, case.subject)
            and (me.id == host or not host or host in (case.reporter, case.subject))]


def review(db, room, me):
    if me.role not in ("host", "moderator"):
        return None
    names = db.scalars(select(players.c.nickname).where(players.c.room_id == room.id))
    redact = re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True))), re.I)
    result = []
    for case in queue(db, room, me):
        content = {}
        if case.kind == "mission":
            content = db.scalar(select(missions.c.prompt).where(
                missions.c.room_id == room.id, missions.c.id == case.ref))
        elif case.kind == "note":
            content = {"custom": db.scalar(select(notes.c.body).where(
                notes.c.room_id == room.id, notes.c.giver == case.subject, notes.c.day == int(case.ref)))}
        result.append(s.Case(id=case.id, kind=case.kind, reason=case.reason,
                             content={k: redact.sub("•••", v) for k, v in content.items()}))
    return result


def image(data):
    if not data:
        raise HTTPException(404, "not_found")
    return Response(data, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})


@router.get("/gallery")
def gallery_items(identity=Depends(room_session), pool: Engine = Depends(engine),
                  now: datetime = Depends(utc_now)) -> list[s.GalleryPhoto]:
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        scoring.advance(db, room, now)
        return [s.GalleryPhoto.model_validate(row) for row in gallery(db, room, me, now)]


@router.get("/gallery/{pid}", response_class=Response)
def gallery_photo(pid: s.MissionId, identity=Depends(room_session), pool: Engine = Depends(engine),
                  now: datetime = Depends(utc_now)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        scoring.advance(db, room, now)
        mid = db.scalar(published(room, me, now).where(evidence.c.photo_id == pid))
        if mid:
            data = db.scalar(select(evidence.c.jpeg).where(evidence.c.mission_id == mid))
        else:
            data = db.scalar(meetings(room).with_only_columns(meeting_photos.c.jpeg).where(
                meeting_photos.c.id == pid))
    return image(data)


@router.get("/reports/{rid}", response_class=Response)
def review_photo(rid: s.MissionId, identity=Depends(room_session), pool: Engine = Depends(engine),
                 now: datetime = Depends(utc_now)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        scoring.advance(db, room, now)
        mid = next((c.ref for c in queue(db, room, me) if c.id == rid and c.kind == "photo"), None)
        data = db.scalar(select(evidence.c.jpeg).where(evidence.c.mission_id == mid))
        if not data and mid:
            data = db.scalar(select(compensation_items.c.jpeg).where(
                compensation_items.c.room_id == room.id, compensation_items.c.id == mid))
        if not data and mid:
            data = db.scalar(select(meeting_photos.c.jpeg).where(
                meeting_photos.c.room_id == room.id, meeting_photos.c.id == mid))
    return image(data)


def photo_target(db, room, me, ref, now):
    # A private mission reference is only usable by the giver.
    private = visible_photos(room).where(missions.c.giver == me.id, missions.c.id == ref)
    mid = db.scalar(private) or db.scalar(published(room, me, now).where(evidence.c.photo_id == ref))
    if not mid:
        item = db.execute(compensation.reviewer_item(room.id, me.id, now)
            .where(compensation_items.c.review_id == ref)
            .with_only_columns(compensation_items.c.id, compensation_items.c.player_id)).first()
        if item:
            return item.id, item.player_id
        return ref, db.scalar(meetings(room).with_only_columns(meeting_photos.c.uploader).where(
            meeting_photos.c.id == ref))
    subject = db.scalar(select(assignments.c.recipient).join(missions).where(
        missions.c.room_id == room.id, missions.c.id == mid))
    return mid, subject


@router.post("/reports", status_code=204)
def report(body: s.Report, identity=Depends(room_session), pool: Engine = Depends(engine),
           now: datetime = Depends(utc_now)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        scoring.advance(db, room, now)
        ref, subject = body.ref, None
        if body.kind == "photo":
            ref, subject = photo_target(db, room, me, ref, now)
        elif body.kind == "note" and len(ref) <= 2:
            subject = db.scalar(select(notes.c.giver).join(assignments).where(
                notes.c.room_id == room.id, assignments.c.recipient == me.id, notes.c.day == int(ref)))
        elif body.kind == "mission":
            m = db.execute(select(missions).join(assignments).where(
                missions.c.room_id == room.id, missions.c.id == ref,
                assignments.c.recipient == me.id)).first()
            if m and m.status in ("offered", "accepted", "protected"):
                subject = m.giver
                if m.status != "protected":
                    db.execute(missions.update().where(missions.c.id == ref).values(status="protected", resolved_at=now))
                    scoring.score(db, room, subject, m.day, "reverse:" + ref, -scoring.ASSIGN, now)
        if not subject or subject == me.id:
            raise HTTPException(404, "not_found")
        if db.scalar(select(reports.c.id).where(
                reports.c.room_id == room.id, reports.c.reporter == me.id,
                reports.c.kind == body.kind, reports.c.ref == ref)):
            raise HTTPException(409, "alreadyReported")
        db.execute(reports.insert().values(id=uuid4().hex, room_id=room.id, reporter=me.id,
                   subject=subject, kind=body.kind, ref=ref, reason=body.reason, created_at=now))
        if body.kind == "photo":
            settle_reviews(db, room, now)


def remove_photo(db, room, mid, now):
    item = db.execute(select(compensation_items.c.status).where(
        compensation_items.c.room_id == room.id, compensation_items.c.id == mid)).first()
    if item:
        db.execute(compensation_items.update().where(compensation_items.c.id == mid).values(
            jpeg=None, status="expired" if item.status == "submitted" else item.status))
        return
    if db.execute(meeting_photos.delete().where(
            meeting_photos.c.room_id == room.id, meeting_photos.c.id == mid)).rowcount:
        return
    db.execute(evidence.delete().where(evidence.c.mission_id == mid))
    # Unrated evidence can no longer be evaluated. Keep already earned ratings.
    db.execute(missions.update().where(missions.c.id == mid, missions.c.status == "submitted")
               .values(status="expired", resolved_at=now))
    settle_reviews(db, room, now)


@router.post("/withdraw", status_code=204)
def withdraw(body: s.PhotoTarget, identity=Depends(room_session), pool: Engine = Depends(engine),
             now: datetime = Depends(utc_now)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        scoring.advance(db, room, now)
        if db.execute(meeting_photos.delete().where(
                meeting_photos.c.room_id == room.id, meeting_photos.c.id == body.id,
                meeting_photos.c.uploader == me.id)).rowcount:
            return
        if db.scalar(select(compensation_items.c.id).where(
                compensation_items.c.room_id == room.id, compensation_items.c.id == body.id,
                compensation_items.c.player_id == me.id, compensation_items.c.jpeg.is_not(None))):
            remove_photo(db, room, body.id, now)
            return
        if not db.scalar(select(missions.c.id).join(assignments).join(evidence).where(
                missions.c.room_id == room.id, missions.c.id == body.id, assignments.c.recipient == me.id)):
            raise HTTPException(404, "not_found")
        remove_photo(db, room, body.id, now)


def expel(db, room, subject, now):
    account = db.scalar(players.update().where(players.c.room_id == room.id, players.c.id == subject,
                        players.c.expelled_at.is_(None)).values(expelled_at=now).returning(players.c.account_id))
    if not account:
        raise HTTPException(409, "not_found")
    db.execute(accounts.update().where(accounts.c.id == account).values(session_hash=None))
    pairs = db.execute(assignments.update().where(
        assignments.c.room_id == room.id, ~assignments.c.suspended,
        (assignments.c.giver == subject) | (assignments.c.recipient == subject)
    ).values(suspended=True).returning(assignments.c.giver, assignments.c.recipient)).all()
    for pair in pairs:
        pending = db.execute(select(missions).where(
            missions.c.room_id == room.id, missions.c.giver == pair.giver,
            missions.c.status.in_(scoring.PENDING))).first()
        if pending and pending.status == "submitted" and pair.recipient != subject:
            scoring.auto_rate(db, room, pending, pair.recipient, now)
        elif pending:
            db.execute(missions.update().where(missions.c.id == pending.id).values(status="expired", resolved_at=now))


@router.post("/resolve", status_code=204)
def resolve(body: s.Resolution, identity=Depends(room_session), pool: Engine = Depends(engine),
            now: datetime = Depends(utc_now)):
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        scoring.advance(db, room, now)
        case = next((c for c in queue(db, room, me) if c.id == body.id), None)
        if not case:
            raise HTTPException(403, "forbidden")
        if body.action == "expel":
            if not body.confirmed:
                raise HTTPException(422, "invalid")
            expel(db, room, case.subject, now)
            settle_reviews(db, room, now)
        if case.kind == "mission" and body.action == "dismiss" and not scoring.finalized(db, room):
            day = db.scalar(select(missions.c.day).where(missions.c.id == case.ref))
            scoring.score(db, room, case.subject, day, "restore:" + case.ref, scoring.ASSIGN, now)
        if case.kind == "photo" and body.action != "dismiss":
            remove_photo(db, room, case.ref, now)
        db.execute(reports.update().where(reports.c.id == case.id).values(
            reviewer=me.id, action=body.action, resolved_at=now))
