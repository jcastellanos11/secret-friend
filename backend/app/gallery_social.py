"""Room-scoped reactions and anonymous comments on published gallery photos."""
from datetime import datetime, timedelta
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Engine, case, func, select

from . import schemas as s, scoring
from .auth import authenticate, authenticate_read, engine, read_snapshot, room_session
from .clock import utc_now
from .moderation import gallery, gallery_source
from .tables import gallery_comments as comments, gallery_reactions as reactions, players, reports

router = APIRouter(prefix="/api/gallery")


def interactions(db, room_id, viewer_id, photo_ids):
    result = {photo_id: s.GalleryInteractions() for photo_id in photo_ids}
    if not result:
        return result
    active = select(players.c.id).where(players.c.room_id == room_id, players.c.expelled_at.is_(None))
    counts = db.execute(select(reactions.c.photo_id, reactions.c.reaction, func.count().label("total"),
        func.max(case((reactions.c.author_id == viewer_id, 1), else_=0)).label("own")).where(
        reactions.c.room_id == room_id, reactions.c.photo_id.in_(photo_ids), reactions.c.author_id.in_(active)
    ).group_by(reactions.c.photo_id, reactions.c.reaction))
    for row in counts:
        result[row.photo_id].counts[row.reaction] = row.total
        if row.own:
            result[row.photo_id].reaction = row.reaction

    blocked = select(reports.c.ref).where(reports.c.room_id == room_id, reports.c.kind == "comment",
                                         reports.c.action.is_(None))
    rows = db.execute(select(comments.c.photo_id, comments.c.id, comments.c.body,
        (comments.c.author_id == viewer_id).label("own")).where(comments.c.room_id == room_id,
        comments.c.photo_id.in_(photo_ids), comments.c.author_id.in_(active), comments.c.id.not_in(blocked)
    ).order_by(comments.c.created_at, comments.c.id))
    for row in rows:
        result[row.photo_id].comments.append(s.GalleryComment(id=row.id, body=row.body, own=row.own))
    return result


@router.get("/feed")
def feed(identity=Depends(room_session), pool: Engine = Depends(engine),
         now: datetime = Depends(utc_now)) -> list[s.GalleryEntry]:
    with read_snapshot(pool) as db:
        room, me = authenticate_read(db, identity)
        photos = gallery(db, room, now, include_versions=True)
        social = interactions(db, room.id, me.id, [photo["id"] for photo in photos])
        return [s.GalleryEntry(**photo, **social[photo["id"]].model_dump()) for photo in photos]


def require_photo(db, room, now, pid):
    if not gallery_source(db, room, now, pid):
        raise HTTPException(404, "not_found")


@router.post("/react")
def react(body: s.ReactToPhoto, identity=Depends(room_session), pool: Engine = Depends(engine),
          now: datetime = Depends(utc_now)) -> s.GalleryInteractions:
    started = monotonic()
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        locked_at = now + timedelta(seconds=monotonic() - started)
        # Capture the pre-reveal reactions before permitting a post-reveal edit.
        if room.drawn_at and locked_at >= scoring.reveal_time(room) and not scoring.finalized(db, room):
            scoring.advance(db, room, locked_at)
        require_photo(db, room, now, body.id)
        key = dict(room_id=room.id, photo_id=body.id, author_id=me.id)
        db.execute(reactions.delete().filter_by(**key))
        if body.reaction is not None:
            db.execute(reactions.insert().values(**key, reaction=body.reaction))
        return interactions(db, room.id, me.id, [body.id])[body.id]


@router.post("/comment")
def comment(body: s.PostGalleryComment, identity=Depends(room_session), pool: Engine = Depends(engine),
            now: datetime = Depends(utc_now)) -> s.GalleryInteractions:
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        require_photo(db, room, now, body.id)
        db.execute(comments.insert().values(id=uuid4().hex, room_id=room.id, photo_id=body.id,
                   author_id=me.id, body=body.body, created_at=now))
        return interactions(db, room.id, me.id, [body.id])[body.id]


@router.post("/delete-comment")
def delete_comment(body: s.PhotoTarget, identity=Depends(room_session), pool: Engine = Depends(engine),
                   now: datetime = Depends(utc_now)) -> s.GalleryInteractions:
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        own = (comments.c.room_id == room.id, comments.c.id == body.id, comments.c.author_id == me.id)
        photo_id = db.scalar(select(comments.c.photo_id).where(*own))
        if not photo_id:
            raise HTTPException(404, "not_found")
        require_photo(db, room, now, photo_id)
        db.execute(comments.delete().where(*own))
        return interactions(db, room.id, me.id, [photo_id])[photo_id]
