"""Room-only gallery and safety review. All changes use the gameplay room lock."""
from datetime import datetime, timedelta
from hashlib import sha256
import re
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import Engine, case, func, select, true, tuple_

from . import compensation, schemas as s, scoring
from .auth import authenticate, authenticate_read, engine, read_snapshot, room_session
from .clock import utc_now
from .photos import thumbnail
from .second_reviews import settle_reviews
from .tables import compensation_missions as compensation_items
from .tables import (bonus_missions, accounts, assignments, evidence, final_notes, gallery_comments, gallery_reactions,
                     meeting_photos, missions, notes, players, reports)

router = APIRouter(prefix="/api")


def visible_photos(room):
    pending = select(reports.c.ref).where(
        reports.c.room_id == room.id, reports.c.kind == "photo", reports.c.action.is_(None))
    return select(evidence.c.mission_id).select_from(evidence).join(missions).where(
        missions.c.room_id == room.id, evidence.c.mission_id.not_in(pending))


def closed_day(room, now):
    if not room.drawn_at or now >= scoring.expires(room):
        return 0
    return next((day for day in range(room.days, 0, -1) if now >= scoring.cutoff(room, day)), 0)


def published(room, day):
    return (visible_photos(room).join(assignments).join(players, players.c.id == assignments.c.recipient)
            .where(missions.c.submitted_at >= scoring.day_start(room, 1),
                   missions.c.submitted_at < scoring.cutoff(room, day),
                   players.c.expelled_at.is_(None), evidence.c.photo_id.is_not(None),
                   func.length(evidence.c.jpeg) > 0))


def published_compensation(room, day):
    item = compensation_items.c
    # Uploads can only occur on the item's designated local day. The stored review
    # deadline can be shortened at final cutoff and is not a submission timestamp.
    return select(item.id, item.day, item.player_id, players.c.nickname, players.c.avatar).select_from(
        compensation_items.join(players, players.c.id == item.player_id)).where(
        item.room_id == room.id, item.day <= day, players.c.expelled_at.is_(None),
        func.length(item.jpeg) > 0, item.id.not_in(compensation.pending_reports(room.id)))


def published_bonus(room, day):
    b = bonus_missions.c
    return select(b.id, b.player_id, b.submitted_at, players.c.nickname, players.c.avatar).select_from(
        bonus_missions.join(players, players.c.id == b.player_id)).where(
        b.room_id == room.id, b.submitted_at >= scoring.day_start(room, 1),
        b.submitted_at < scoring.cutoff(room, day), players.c.expelled_at.is_(None),
        func.length(b.jpeg) > 0, b.id.not_in(compensation.pending_reports(room.id)))


def bonus_gallery_id(mid):
    return sha256(f"bonus-gallery:{mid}".encode()).hexdigest()[:32]


def bonus_gallery_target(db, room, day, pid):
    return next((row for row in db.execute(published_bonus(room, day)) if bonus_gallery_id(row.id) == pid), None)


def compensation_gallery_id(item_id):
    # Use a separate, stable ID without exposing the owner's mission or review ID.
    return sha256(f"compensation-gallery:{item_id}".encode()).hexdigest()[:32]


def compensation_gallery_target(db, room, day, pid):
    for row in db.execute(published_compensation(room, day)):
        if compensation_gallery_id(row.id) == pid:
            return row


def meetings(room):
    pending = select(reports.c.ref).where(
        reports.c.room_id == room.id, reports.c.kind == "photo", reports.c.action.is_(None))
    return select(meeting_photos.c.id, meeting_photos.c.uploader, players.c.nickname, players.c.avatar
                  ).select_from(meeting_photos).join(players).where(
        meeting_photos.c.room_id == room.id, players.c.expelled_at.is_(None),
        meeting_photos.c.id.not_in(pending))


def gallery(db, room, now, *, include_versions=False):
    if now >= scoring.expires(room):
        return []
    day = closed_day(room, now)
    photos = []
    if day:
        photo_day = case(*[(missions.c.submitted_at < scoring.cutoff(room, number), number)
                           for number in range(1, day + 1)])
        query = published(room, day).with_only_columns(
            evidence.c.photo_id.label("id"), photo_day.label("day"), players.c.nickname, players.c.avatar)
        if include_versions:
            query = query.add_columns(evidence.c.image_version)
        photos.extend(dict(row) for row in db.execute(query).mappings())
        compensation_query = published_compensation(room, day)
        if include_versions:
            compensation_query = compensation_query.add_columns(compensation_items.c.image_version)
        for row in db.execute(compensation_query):
            photo = dict(id=compensation_gallery_id(row.id), day=row.day, nickname=row.nickname, avatar=row.avatar)
            if include_versions:
                photo["image_version"] = row.image_version
            photos.append(photo)
        query = published_bonus(room, day)
        if include_versions:
            query = query.add_columns(bonus_missions.c.image_version)
        for row in db.execute(query):
            number = next(n for n in range(1, day + 1) if scoring.utc(row.submitted_at) < scoring.cutoff(room, n))
            photo = dict(id=bonus_gallery_id(row.id), day=number, nickname=row.nickname, avatar=row.avatar)
            if include_versions:
                photo["image_version"] = row.image_version
            photos.append(photo)
        photos.sort(key=lambda p: (p["day"], p["id"]))
    for p in db.execute(meetings(room).order_by(meeting_photos.c.id)):
        photos.append(dict(id=p.id, day=None, nickname=p.nickname, avatar=p.avatar))
    return photos


def gallery_value(db, query, table, id_column, variant):
    if variant == "full":
        return db.scalar(query.with_only_columns(table.c.jpeg))
    if variant == "thumbnail":
        if table is meeting_photos:
            return db.execute(query.with_only_columns(table.c.jpeg, true())).first()
        return db.execute(query.with_only_columns(func.coalesce(table.c.thumbnail, table.c.jpeg),
                                                  table.c.thumbnail.is_(None))).first()
    return db.scalar(query.with_only_columns(id_column))


def gallery_source(db, room, now, pid, *, variant="id"):
    if now >= scoring.expires(room):
        return None
    day = closed_day(room, now)
    if day:
        query = published(room, day).where(evidence.c.photo_id == pid)
        if result := gallery_value(db, query, evidence, evidence.c.mission_id, variant):
            return result
        if item := compensation_gallery_target(db, room, day, pid):
            if variant == "id":
                return item.id
            query = select(compensation_items.c.id).where(compensation_items.c.id == item.id)
            return gallery_value(db, query, compensation_items, compensation_items.c.id, variant)
        if item := bonus_gallery_target(db, room, day, pid):
            query = select(bonus_missions.c.id).where(bonus_missions.c.id == item.id)
            return gallery_value(db, query, bonus_missions, bonus_missions.c.id, variant)
    query = meetings(room).where(meeting_photos.c.id == pid)
    return gallery_value(db, query, meeting_photos, meeting_photos.c.id, variant)


def queue(db, room, me, report_id=None):
    if me.role not in ("host", "moderator"):
        return []
    host = me.id if me.role == "host" else db.scalar(select(players.c.id).where(
        players.c.room_id == room.id, players.c.role == "host", players.c.expelled_at.is_(None)))
    query = select(reports).where(
        reports.c.room_id == room.id, reports.c.action.is_(None),
        (reports.c.kind != "comment") | reports.c.ref.in_(select(gallery_comments.c.id).where(
            gallery_comments.c.room_id == room.id))).order_by(reports.c.created_at)
    if report_id is not None:
        query = query.where(reports.c.id == report_id)
    pending = db.execute(query)
    return [case for case in pending
            if me.id not in (case.reporter, case.subject)
            and (me.id == host or not host or host in (case.reporter, case.subject))]


def review(db, room, me):
    if me.role not in ("host", "moderator"):
        return None
    cases = queue(db, room, me)
    if not cases:
        return []
    names = db.scalars(select(players.c.nickname).where(players.c.room_id == room.id))
    redact = re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True))), re.I)
    contents = {}
    mission_refs = [case.ref for case in cases if case.kind == "mission"]
    if mission_refs:
        contents.update({("mission", ref): prompt for ref, prompt in db.execute(select(missions.c.id, missions.c.prompt)
            .where(missions.c.room_id == room.id, missions.c.id.in_(mission_refs)))})
    comment_refs = [case.ref for case in cases if case.kind == "comment"]
    if comment_refs:
        contents.update({("comment", ref): {"custom": body} for ref, body in db.execute(
            select(gallery_comments.c.id, gallery_comments.c.body)
            .where(gallery_comments.c.room_id == room.id, gallery_comments.c.id.in_(comment_refs)))})
    final_refs = [case.ref for case in cases if case.kind == "final_note"]
    if final_refs:
        contents.update({("final_note", ref): {"custom": body} for ref, body in db.execute(
            select(final_notes.c.id, final_notes.c.body)
            .where(final_notes.c.room_id == room.id, final_notes.c.id.in_(final_refs)))})
    note_refs = {(case.subject, int(case.ref)) for case in cases if case.kind == "note"}
    note_bodies = {}
    if note_refs:
        note_bodies = {(giver, day): {"custom": body} for giver, day, body in db.execute(
            select(notes.c.giver, notes.c.day, notes.c.body).where(notes.c.room_id == room.id,
                tuple_(notes.c.giver, notes.c.day).in_(note_refs)))}
    result = []
    for case in cases:
        if case.kind == "note":
            content = note_bodies.get((case.subject, int(case.ref)), {})
        else:
            content = contents.get((case.kind, case.ref), {})
        result.append(s.Case(id=case.id, kind=case.kind, reason=case.reason,
                             content={key: redact.sub("•••", value) for key, value in content.items()}))
    return result


def image(data):
    if not data:
        raise HTTPException(404, "not_found")
    return Response(data, media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})


@router.get("/gallery")
def gallery_items(identity=Depends(room_session), pool: Engine = Depends(engine),
                  now: datetime = Depends(utc_now)) -> list[s.GalleryPhoto]:
    with read_snapshot(pool) as db:
        room, _ = authenticate_read(db, identity)
        return [s.GalleryPhoto.model_validate(row) for row in gallery(db, room, now)]


@router.get("/gallery/{pid}", response_class=Response)
def gallery_photo(pid: s.MissionId, identity=Depends(room_session), pool: Engine = Depends(engine),
                  now: datetime = Depends(utc_now)):
    with read_snapshot(pool) as db:
        room, _ = authenticate_read(db, identity)
        data = gallery_source(db, room, now, pid, variant="full")
    return image(data)


@router.get("/gallery/{pid}/thumbnail", response_class=Response)
def gallery_thumbnail(pid: s.MissionId, identity=Depends(room_session), pool: Engine = Depends(engine),
                      now: datetime = Depends(utc_now)):
    with read_snapshot(pool) as db:
        room, _ = authenticate_read(db, identity)
        result = gallery_source(db, room, now, pid, variant="thumbnail")
    if result is None or not result[0]:
        raise HTTPException(404, "not_found")
    data, needs_resize = result
    return image(thumbnail(data) if needs_resize else data)


@router.get("/reports/{rid}", response_class=Response)
def review_photo(rid: s.MissionId, identity=Depends(room_session), pool: Engine = Depends(engine),
                 now: datetime = Depends(utc_now)):
    with read_snapshot(pool) as db:
        room, me = authenticate_read(db, identity)
        if now >= scoring.expires(room):
            raise HTTPException(404, "not_found")
        mid = next((case.ref for case in queue(db, room, me, rid) if case.kind == "photo"), None)
        if mid is None:
            raise HTTPException(404, "not_found")
        data = db.scalar(select(func.coalesce(
            select(evidence.c.jpeg).join(missions).where(missions.c.room_id == room.id,
                                                       evidence.c.mission_id == mid).scalar_subquery(),
            select(bonus_missions.c.jpeg).where(bonus_missions.c.room_id == room.id, bonus_missions.c.id == mid).scalar_subquery(),
            select(compensation_items.c.jpeg).where(compensation_items.c.room_id == room.id,
                                                    compensation_items.c.id == mid).scalar_subquery(),
            select(meeting_photos.c.jpeg).where(meeting_photos.c.room_id == room.id,
                                               meeting_photos.c.id == mid).scalar_subquery())))
    return image(data)


def photo_target(db, room, me, ref, now):
    # A private mission reference is only usable by the giver.
    private = visible_photos(room).where(missions.c.giver == me.id, missions.c.id == ref)
    mid = db.scalar(private)
    day = closed_day(room, now)
    if not mid and day:
        mid = db.scalar(published(room, day).where(evidence.c.photo_id == ref))
        if not mid:
            item = compensation_gallery_target(db, room, day, ref)
            if item:
                return item.id, item.player_id
    if not mid:
        if day and (bonus := bonus_gallery_target(db, room, day, ref)):
            return bonus.id, bonus.player_id
        bonus = db.execute(compensation.reviewer_item(room.id, me.id, now, bonus_missions)
            .where(bonus_missions.c.review_id == ref).with_only_columns(
                bonus_missions.c.id, bonus_missions.c.player_id)).first()
        if bonus:
            return bonus.id, bonus.player_id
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
    started = monotonic()
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        now += timedelta(seconds=monotonic() - started)
        scoring.advance(db, room, now)
        ref, subject = body.ref, None
        if body.kind == "photo":
            ref, subject = photo_target(db, room, me, ref, now)
        elif body.kind == "comment":
            comment = db.execute(select(gallery_comments.c.photo_id, gallery_comments.c.author_id).where(
                gallery_comments.c.room_id == room.id, gallery_comments.c.id == ref)).first()
            if comment and gallery_source(db, room, now, comment.photo_id):
                subject = comment.author_id
        elif body.kind == "final_note":
            subject = db.scalar(select(final_notes.c.sender).where(final_notes.c.room_id == room.id,
                final_notes.c.id == ref, final_notes.c.recipient == me.id))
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


def remove_photo_interactions(db, room_id, photo_id):
    if photo_id:
        for table in (gallery_reactions, gallery_comments):
            db.execute(table.delete().where(table.c.room_id == room_id, table.c.photo_id == photo_id))


def remove_photo(db, room, mid, now):
    bonus = db.execute(select(bonus_missions.c.status).where(
        bonus_missions.c.room_id == room.id, bonus_missions.c.id == mid)).first()
    if bonus:
        db.execute(bonus_missions.update().where(bonus_missions.c.id == mid).values(
            jpeg=None, thumbnail=None, image_version=None,
            status="expired" if bonus.status == "submitted" else bonus.status))
        remove_photo_interactions(db, room.id, bonus_gallery_id(mid))
        return
    item = db.execute(select(compensation_items.c.status).where(
        compensation_items.c.room_id == room.id, compensation_items.c.id == mid)).first()
    if item:
        db.execute(compensation_items.update().where(compensation_items.c.id == mid).values(
            jpeg=None, thumbnail=None, image_version=None,
            status="expired" if item.status == "submitted" else item.status))
        remove_photo_interactions(db, room.id, compensation_gallery_id(mid))
        return
    if db.execute(meeting_photos.delete().where(
            meeting_photos.c.room_id == room.id, meeting_photos.c.id == mid)).rowcount:
        remove_photo_interactions(db, room.id, mid)
        return
    photo_id = db.scalar(evidence.delete().where(evidence.c.mission_id == mid).returning(evidence.c.photo_id))
    remove_photo_interactions(db, room.id, photo_id)
    # Unrated evidence can no longer be evaluated. Keep already earned ratings.
    db.execute(missions.update().where(missions.c.id == mid, missions.c.status == "submitted")
               .values(status="expired", resolved_at=now))
    settle_reviews(db, room, now)


@router.post("/withdraw", status_code=204)
def withdraw(body: s.PhotoTarget, identity=Depends(room_session), pool: Engine = Depends(engine),
             now: datetime = Depends(utc_now)):
    started = monotonic()
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        now += timedelta(seconds=monotonic() - started)
        scoring.advance(db, room, now)
        if db.execute(meeting_photos.delete().where(
                meeting_photos.c.room_id == room.id, meeting_photos.c.id == body.id,
                meeting_photos.c.uploader == me.id)).rowcount:
            remove_photo_interactions(db, room.id, body.id)
            return
        if db.scalar(select(bonus_missions.c.id).where(
            bonus_missions.c.room_id == room.id, bonus_missions.c.id == body.id,
            bonus_missions.c.player_id == me.id, bonus_missions.c.jpeg.is_not(None))):
            remove_photo(db, room, body.id, now)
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
            missions.c.status.in_(scoring.PENDING))).all()
        for mission in pending:
            if mission.status == "submitted" and pair.recipient != subject:
                scoring.auto_rate(db, room, mission, pair.recipient, now)
            else:
                db.execute(missions.update().where(missions.c.id == mission.id).values(status="expired", resolved_at=now))


@router.post("/resolve", status_code=204)
def resolve(body: s.Resolution, identity=Depends(room_session), pool: Engine = Depends(engine),
            now: datetime = Depends(utc_now)):
    started = monotonic()
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        now += timedelta(seconds=monotonic() - started)
        scoring.advance(db, room, now)
        case = next((c for c in queue(db, room, me) if c.id == body.id), None)
        if not case:
            raise HTTPException(403, "forbidden")
        if case.kind == "comment" and body.action not in ("dismiss", "remove"):
            raise HTTPException(422, "invalid")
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
        if case.kind == "comment" and body.action == "remove":
            db.execute(gallery_comments.delete().where(gallery_comments.c.room_id == room.id,
                                                       gallery_comments.c.id == case.ref))
        db.execute(reports.update().where(reports.c.id == case.id).values(
            reviewer=me.id, action=body.action, resolved_at=now))
