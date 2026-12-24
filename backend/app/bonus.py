"""Host offers using the existing private evidence and evaluation pipeline."""
from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import Engine, select
from starlette.concurrency import run_in_threadpool

from . import schemas as s, scoring
from .auth import engine, room_session
from .catalog import CATALOG
from .clock import utc_now
from .compensation_routes import submit_photo, private_photo, evaluate_photo
from .game import turn
from .notifications import notify
from .photos import EvidenceImages, read_evidence
from .tables import bonus_missions, players

router = APIRouter(prefix="/api")


@router.post("/bonus-missions", status_code=204)
def offer(body: s.BonusOffer, identity=Depends(room_session), now: datetime = Depends(utc_now),
          pool: Engine = Depends(engine)):
    with turn(pool, identity, now) as (db, room, me, day):
        if me.role != "host":
            raise HTTPException(403, "forbidden")
        if not db.scalar(select(players.c.id).where(players.c.room_id == room.id,
                players.c.id == body.player_id, players.c.expelled_at.is_(None))):
            raise HTTPException(404, "not_found")
        if (body.catalog_id is None) == (body.custom is None):
            raise HTTPException(422, "invalid")
        prompt = {"custom": body.custom} if body.custom else CATALOG.get(body.catalog_id)
        if not prompt:
            raise HTTPException(422, "invalid")
        mid = uuid4().hex
        db.execute(bonus_missions.insert().values(id=mid, room_id=room.id, player_id=body.player_id,
            reviewer=me.id, day=day, prompt=prompt, status="offered", created_at=now,
            completion_deadline=min(now + scoring.MISSION_WINDOW, scoring.cutoff(room, room.days))))
        notify(db, room.id, body.player_id, "bonus_assigned", mid, now)


async def read_photo(item_id: s.MissionId, request: Request, identity=Depends(room_session),
                     now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    await run_in_threadpool(submit_photo, item_id, pool, identity, now, table=bonus_missions)
    return await read_evidence(request)


@router.post("/bonus-evidence/{item_id}", status_code=204)
def upload(item_id: s.MissionId, images: EvidenceImages = Depends(read_photo), identity=Depends(room_session),
           now: datetime = Depends(utc_now, use_cache=False), pool: Engine = Depends(engine)):
    submit_photo(item_id, pool, identity, now, images, table=bonus_missions)


async def read_replacement(item_id: s.MissionId, request: Request, identity=Depends(room_session),
                           now: datetime = Depends(utc_now), pool: Engine = Depends(engine)):
    await run_in_threadpool(submit_photo, item_id, pool, identity, now, replacing=True, table=bonus_missions)
    return await read_evidence(request)


@router.post("/bonus-evidence/{item_id}/replace", status_code=204)
def replace(item_id: s.MissionId, images: EvidenceImages = Depends(read_replacement),
            identity=Depends(room_session), now: datetime = Depends(utc_now, use_cache=False),
            pool: Engine = Depends(engine)):
    submit_photo(item_id, pool, identity, now, images, replacing=True, table=bonus_missions)


@router.get("/bonus-evidence/{photo_id}")
def photo(photo_id: s.MissionId, identity=Depends(room_session), now: datetime = Depends(utc_now),
          pool: Engine = Depends(engine)):
    return private_photo(photo_id, identity, now, pool, bonus_missions)


@router.post("/bonus-evaluate", status_code=204)
def evaluate(body: s.Rating, identity=Depends(room_session), now: datetime = Depends(utc_now),
             pool: Engine = Depends(engine)):
    evaluate_photo(body, identity, now, pool, bonus_missions)
