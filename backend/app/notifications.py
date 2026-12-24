"""Participant notifications created within the existing room transaction."""
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator
from sqlalchemy import Engine, func, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .auth import engine, owner, read_snapshot, session
from .clock import utc_now
from .schemas import MissionId
from .tables import assignments, notifications, players, rooms

router = APIRouter(prefix="/api")
Kind = Literal["bonus_assigned", "bonus_review", "bonus_rated", "note_received", "final_note_received", "mission_assigned", "mission_completed", "mission_rated",
               "mission_auto_rated", "mission_rejected", "final_reveal",
               "second_review_assigned", "second_review_resolved", "compensation_available",
               "compensation_review", "compensation_rated"]


def notify(db, room_id, player_id, kind: Kind, event_key, now):
    notify_players(db, room_id, (player_id,), kind, event_key, now)


def notify_players(db, room_id, player_ids, kind: Kind, event_key, now):
    rows = [dict(id=uuid4().hex, room_id=room_id, player_id=player_id, kind=kind,
                 event_key=event_key, created_at=now) for player_id in player_ids]
    if not rows:
        return
    insert = sqlite_insert if db.dialect.name == "sqlite" else postgres_insert
    db.execute(insert(notifications).values(rows).on_conflict_do_nothing(
        index_elements=["room_id", "player_id", "kind", "event_key"]))


def notify_recipient(db, room_id, giver, kind: Kind, event_key, now):
    recipient = db.scalar(select(assignments.c.recipient).where(
        assignments.c.room_id == room_id, assignments.c.giver == giver,
        ~assignments.c.suspended))
    if recipient is not None:
        notify(db, room_id, recipient, kind, event_key, now)


class Notification(BaseModel):
    id: str
    room_id: str
    timezone: str
    kind: Kind
    created_at: datetime
    read_at: datetime | None

    @field_validator("created_at", "read_at")
    @classmethod
    def attach_utc(cls, value):
        # SQLite test fixtures return naive timestamps.
        return value.replace(tzinfo=timezone.utc) if value and value.tzinfo is None else value


class Inbox(BaseModel):
    unread: int
    items: list[Notification]


def memberships(account_id):
    return select(players.c.id).where(
        players.c.account_id == account_id, players.c.expelled_at.is_(None))


@router.get("/notifications")
def inbox(identity=Depends(session), pool: Engine = Depends(engine)) -> Inbox:
    with read_snapshot(pool) as db:
        account = owner(db, identity, lock=False)
        mine = notifications.c.player_id.in_(memberships(account.id))
        unread = db.scalar(select(func.count()).select_from(notifications).where(
            mine, notifications.c.read_at.is_(None)))
        rows = db.execute(select(
            notifications.c.id, notifications.c.room_id, rooms.c.timezone, notifications.c.kind,
            notifications.c.created_at, notifications.c.read_at,
        ).select_from(notifications.join(rooms, notifications.c.room_id == rooms.c.id)
        ).where(mine).order_by(
            notifications.c.created_at.desc(), notifications.c.id.desc()).limit(50))
        return Inbox(unread=unread, items=list(rows.mappings()))


def mark_read(pool, identity, now, notification_id=None):
    with pool.begin() as db:
        account = owner(db, identity)
        update = notifications.update().where(notifications.c.player_id.in_(memberships(account.id)))
        if notification_id is not None:
            # Preserve the first read timestamp and make retries idempotent.
            changed = db.execute(update.where(notifications.c.id == notification_id).values(
                read_at=func.coalesce(notifications.c.read_at, now)))
            if not changed.rowcount:
                raise HTTPException(404, "not_found")
        else:
            db.execute(update.where(notifications.c.read_at.is_(None)).values(read_at=now))


@router.post("/notifications/read-all", status_code=204)
def read_all(identity=Depends(session), now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    mark_read(pool, identity, now)


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_one(notification_id: MissionId, identity=Depends(session),
             now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    mark_read(pool, identity, now, notification_id)
