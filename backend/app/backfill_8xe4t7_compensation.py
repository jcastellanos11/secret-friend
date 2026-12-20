"""One-time operations command for the missed Day 2 batch in room 8XE4T7."""
import argparse
from collections import Counter
from datetime import date
import json
import os
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from . import compensation, scoring
from .db import database_engine
from .tables import compensation_batches, compensation_missions, finals, players, rooms, score_events, settlements

ROOM_ID = "a14d7d3433e5459d8d3ad9e96ab57b71"
ROOM_CODE = "8XE4T7"
SOURCE_DAY, TARGET_DAY = 2, 3
ROOM_START = date(2026, 12, 19)
TIMEZONE = "Europe/Istanbul"


def backfill(db, mode, *, now=None):
    query = select(rooms).where(rooms.c.id == ROOM_ID, rooms.c.code == ROOM_CODE)
    room = db.execute(query.with_for_update() if mode == "apply" else query).first()
    if not room or room.timezone != TIMEZONE or room.start_date != ROOM_START or room.days < TARGET_DAY:
        raise ValueError("Room 8XE4T7 does not match the expected Istanbul game calendar.")

    def current_time():
        return now if now is not None else db.scalar(select(func.clock_timestamp()))

    instant = current_time()
    opens = scoring.day_start(room, TARGET_DAY)
    closes = scoring.cutoff(room, TARGET_DAY)
    activation = compensation.activation(db)
    settled = db.scalar(select(settlements.c.settled_at).where(
        settlements.c.room_id == room.id, settlements.c.day == SOURCE_DAY))
    later_settlement = db.scalar(select(settlements.c.day).where(
        settlements.c.room_id == room.id, settlements.c.day >= TARGET_DAY).limit(1))
    finalized = db.scalar(select(finals.c.room_id).where(finals.c.room_id == room.id))
    legacy = db.scalar(select(func.count()).select_from(score_events).where(
        score_events.c.room_id == room.id, score_events.c.day == SOURCE_DAY, score_events.c.event == "no_mission"))
    batch = select(compensation_batches.c.room_id).where(
        compensation_batches.c.room_id == room.id, compensation_batches.c.source_day == SOURCE_DAY)
    already_recorded = db.scalar(batch) is not None
    expected = compensation.shortfalls(db, room, SOURCE_DAY)

    blockers = []
    if not room.drawn_at or finalized or later_settlement or not opens <= instant < closes:
        blockers.append("Day 3 is not open for play.")
    if not settled or not opens <= scoring.utc(settled) < closes:
        blockers.append("Day 2 has no settlement in the expected closure window.")
    if not scoring.day_start(room, SOURCE_DAY) < activation < opens:
        blockers.append("Activation does not fall within the expected Day 2 rollout window.")
    if legacy:
        blockers.append("Day 2 has legacy no-mission score events.")
    if already_recorded:
        blockers.append("The Day 2 batch already exists.")
    can_apply = not blockers

    created = mode == "apply" and can_apply
    if mode == "apply" and not already_recorded:
        if not can_apply:
            raise ValueError(" ".join(blockers))
        compensation.generate(db, room, SOURCE_DAY, TARGET_DAY, instant)

    rows = db.execute(select(compensation_missions.c.player_id, compensation_missions.c.day,
                             compensation_missions.c.slot, compensation_missions.c.status).where(
        compensation_missions.c.room_id == room.id, compensation_missions.c.source_day == SOURCE_DAY)).all()
    recorded = Counter(row.player_id for row in rows)
    active_shortfalls = {player: count for player, count in expected.items() if count}
    verified = (db.scalar(batch) is not None and not legacy and recorded == active_shortfalls
                and all(row.day == TARGET_DAY and row.slot <= expected.get(row.player_id, 0) for row in rows))
    if created:
        if not verified or any(row.status != "offered" for row in rows):
            raise ValueError("The generated batch did not match the expected Day 3 offers. Rolled back.")
        if current_time() >= closes:
            raise ValueError("Day 3 closed while creating the batch. Rolled back.")

    names = dict(db.execute(select(players.c.id, players.c.nickname).where(
        players.c.room_id == room.id, players.c.id.in_(expected.keys() | recorded.keys()))).all())
    local = ZoneInfo(TIMEZONE)
    return dict(
        room=ROOM_CODE, source_day=SOURCE_DAY, playable_day=TARGET_DAY,
        day_opens=opens.astimezone(local).isoformat(), day_closes=closes.astimezone(local).isoformat(),
        activated_at=activation.astimezone(local).isoformat(),
        source_settled_at=scoring.utc(settled).astimezone(local).isoformat() if settled else None,
        legacy_events=legacy, can_apply=can_apply and not created, blockers=blockers,
        outcome="created" if created else "already_recorded" if already_recorded else mode,
        expected_total=sum(expected.values()), recorded_total=len(rows), verified=verified,
        statuses=dict(Counter(row.status for row in rows)),
        recipients=[dict(nickname=names[player], expected=expected.get(player, 0), recorded=recorded[player])
                    for player in sorted(names, key=lambda player: names[player].casefold())],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preview", "apply", "verify"))
    args = parser.parse_args()
    if not os.getenv("DATABASE_URL", "").strip():
        parser.error("Export the intended production PostgreSQL DATABASE_URL explicitly.")
    if args.mode == "apply" and not os.getenv("MISSION_CATALOG", "").strip():
        parser.error("Set MISSION_CATALOG to the reviewed production catalog before applying.")
    engine = database_engine()
    if engine.dialect.name != "postgresql":
        parser.error("This operations command requires PostgreSQL.")
    try:
        with engine.begin() as db:
            if args.mode != "apply":
                db.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            result = backfill(db, args.mode)
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.mode == "verify" and not result["verified"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
