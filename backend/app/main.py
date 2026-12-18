from datetime import datetime
from typing import Literal

from fastapi import Depends, FastAPI
from pydantic import BaseModel

from .clock import utc_now

app = FastAPI()


class Health(BaseModel):
    status: Literal["ok"]
    timestamp: datetime


@app.get("/health")
def health(now: datetime = Depends(utc_now)) -> Health:
    return Health(status="ok", timestamp=now)
