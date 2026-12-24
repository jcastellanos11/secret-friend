"""Read-only audit of score events within an authenticated room."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import Engine, select

from . import scoring
from .auth import authenticate, engine, room_session
from .clock import utc_now
from .schemas import MissionId
from .tables import missions, players, score_events

router = APIRouter(prefix="/api")
ScoreAction = Literal["note", "assign", "rating", "automatic_rating", "missed_rating",
                      "no_mission", "missed_assignment", "triple", "reverse", "restore",
                      "solver", "discovered", "rating_adjustment", "second_review", "compensation_rate", "compensation_auto",
                      "day1_game_incident_compensation", "award", "bonus_rate", "bonus_auto", "other"]


class ScoreEntry(BaseModel):
    day: int
    action: ScoreAction
    amount: int
    created_at: datetime
    award: str | None = None


class ScoreHistory(BaseModel):
    earned: int
    penalties: int
    score: int
    entries: list[ScoreEntry]


def action_for(event, automatically_rated):
    if event == "day1_game_incident_compensation":
        return event
    kind, _, ref = event.partition(":")
    if kind == "rate":
        return "automatic_rating" if ref in automatically_rated else "rating"
    if kind in {"bonus_rate", "bonus_auto", "award", "note", "assign", "missed_rating", "no_mission", "missed_assignment", "triple",
                "reverse", "restore", "solver", "discovered", "rating_adjustment", "second_review", "compensation_rate", "compensation_auto"}:
        return kind
    return "other"


@router.get("/score-history", response_model_exclude_none=True)
def history(player_id: MissionId | None = None, identity=Depends(room_session),
            now: datetime = Depends(utc_now), pool: Engine = Depends(engine)) -> ScoreHistory:
    with pool.begin() as db:
        room, me = authenticate(db, identity)
        target = player_id or me.id
        if target != me.id:
            if me.role != "host":
                raise HTTPException(403, "forbidden")
            if not db.scalar(select(players.c.id).where(players.c.room_id == room.id,
                                                       players.c.id == target)):
                raise HTTPException(404, "not_found")
        scoring.advance(db, room, now)
        rows = db.execute(select(
            score_events.c.day, score_events.c.event, score_events.c.amount, score_events.c.created_at,
        ).where(score_events.c.room_id == room.id, score_events.c.player_id == target)
            .order_by(score_events.c.day.desc(), score_events.c.created_at.desc(), score_events.c.event))
        automatic = set(db.scalars(select(missions.c.id).where(
            missions.c.room_id == room.id, missions.c.status == "auto_rated")))
        # The audit shows minute-level times without exposing raw event keys or exact write times.
        entries = [ScoreEntry(day=row.day, action=action_for(row.event, automatic), amount=row.amount,
                              created_at=scoring.utc(row.created_at).replace(second=0, microsecond=0),
                              award=row.event.partition(":")[2] if row.event.startswith("award:") else None)
                   for row in rows]
        earned = sum(row.amount for row in entries if row.amount > 0)
        penalties = sum(row.amount for row in entries if row.amount < 0)
        return ScoreHistory(earned=earned, penalties=penalties, score=earned + penalties, entries=entries)
