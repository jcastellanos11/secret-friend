import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import os
from collections import Counter
from datetime import datetime
from time import monotonic
from typing import Literal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from .clock import utc_now
from .auth import engine, router as auth_router
from .settle import run as settle_rooms
from .rooms import router
from .game import router as game_router
from .finale import router as finale_router
from .bonus import router as bonus_router
from .moderation import router as moderation_router
from .notifications import router as notification_router
from .score_history import router as score_history_router
from .review_routes import router as second_review_router
from .compensation_routes import router as compensation_router
from .gallery_social import router as gallery_social_router

WRITE_LIMIT = 60


async def settlement_loop():
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(settle_rooms, engine(), utc_now())
        except SQLAlchemyError:
            logging.getLogger(__name__).warning("Settlement failed. Retrying next minute.")


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(settlement_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)
app.include_router(router)
app.include_router(game_router)
app.include_router(finale_router)
app.include_router(gallery_social_router)
app.include_router(moderation_router)
app.include_router(notification_router)
app.include_router(score_history_router)
app.include_router(second_review_router)
app.include_router(compensation_router)
app.include_router(bonus_router)
attempts = Counter()
window = 0


@app.middleware("http")
async def protect_api(request: Request, call_next):
    global window
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    if request.method == "POST":
        minute = int(monotonic() // 60)
        if window != minute:
            attempts.clear()
            window = minute
        key = (request.client.host if request.client else "", request.url.path.split("/", 3)[2])
        attempts[key] += 1
        limit = 10 if key[1] in {"login", "recover", "recovery-code", "register"} else WRITE_LIMIT
        if attempts[key] > limit:
            return JSONResponse({"detail": "limited"}, 429, headers={"Cache-Control": "no-store"})
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    # Never echo invalid request fields, including passwords or recovery codes.
    if request.url.path == "/api/login":
        return JSONResponse({"detail": "invalid_credentials"}, 401)
    return JSONResponse({"detail": "invalid"}, 422)


@app.exception_handler(SQLAlchemyError)
async def unavailable(request, exc):
    return JSONResponse({"detail": "unavailable"}, 503)


class Health(BaseModel):
    status: Literal["ok"]
    timestamp: datetime


@app.get("/health")
def health(now: datetime = Depends(utc_now)) -> Health:
    return Health(status="ok", timestamp=now)


# Keep CORS outside the rate limiter so preflight and error responses work.
origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "").split(",") if origin.strip()]
if origins:
    if "*" in origins:
        raise RuntimeError("CORS_ORIGINS must list exact frontend origins.")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Room-Id"],
    )
