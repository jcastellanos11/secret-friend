from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.clock import utc_now
from app.main import app


@pytest.fixture
def client():
    app.dependency_overrides[utc_now] = lambda: datetime(2026, 1, 1, tzinfo=timezone.utc)
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(utc_now)


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["timestamp"].replace("Z", "+00:00") == "2026-01-01T00:00:00+00:00"
