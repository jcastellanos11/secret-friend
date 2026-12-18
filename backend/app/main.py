from collections import Counter
from datetime import datetime
from time import monotonic
from typing import Literal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from .clock import utc_now
from .auth import router as auth_router
from .rooms import router

WRITE_LIMIT = 60
app = FastAPI()
app.include_router(auth_router)
app.include_router(router)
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
        key = (request.client.host if request.client else "", request.url.path.rstrip("/"))
        attempts[key] += 1
        limit = 10 if key[1] in {"/api/login", "/api/recover", "/api/recovery-code", "/api/register"} else WRITE_LIMIT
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
