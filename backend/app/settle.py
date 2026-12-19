"""Run periodically with python -m app.settle, even when no browser is connected."""
from sqlalchemy import select

from .clock import utc_now
from .db import database_engine
from .scoring import advance
from .tables import evidence, finals, meeting_photos, missions, rooms


def run(pool, now):
    with pool.connect() as db:
        finished = select(finals.c.room_id).where(finals.c.room_id == rooms.c.id).exists()
        gathering = select(meeting_photos.c.id).where(meeting_photos.c.room_id == rooms.c.id).exists()
        retained = select(evidence.c.mission_id).join(missions).where(
            missions.c.room_id == rooms.c.id).exists()
        ids = db.scalars(select(rooms.c.id).where(
            rooms.c.drawn_at.is_not(None), ~finished | retained | gathering)).all()
    for room_id in ids:
        with pool.begin() as db:
            room = db.execute(select(rooms).where(rooms.c.id == room_id).with_for_update()).one()
            advance(db, room, now)


if __name__ == "__main__":
    run(database_engine(), utc_now())
