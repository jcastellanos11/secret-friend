from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from io import BytesIO

from PIL import Image
import pytest
from sqlalchemy import select

from app.clock import utc_now
from app.main import app
from app.settle import run
from app.tables import score_events, settlements
from test_rooms import POSTGRES, SETTINGS, original_pool, pool, client, lobby, appoint, headers, me, profile


def at(day, hour=0):
    now = datetime(2030, 1, day, hour, tzinfo=timezone.utc)
    app.dependency_overrides[utc_now] = lambda: now
    return now


@pytest.fixture
def pair(client):
    keys, _ = lobby(client)
    appoint(client, keys)
    assert client.post("/api/draw", headers=headers(keys[0])).status_code == 204
    assert post(client, keys[0], "notes", day=1, body="early").status_code == 409
    at(2)
    # Choose a relationship for which the host has no photo privileges.
    for giver in keys[1:]:
        index = int(me(client, giver)["recipient"]["nickname"][-1])
        if index:
            return giver, keys[index], keys[0]


def post(client, key, path, **values):
    return client.post("/api/" + path, headers=headers(key), json=values)


def play(client, key):
    return me(client, key)["play"]


def offer(client, giver, **choice):
    view = play(client, giver)
    response = post(client, giver, "missions", day=view["day"], attempt=view["next_attempt"],
                    **(choice or {"custom": "Find a leaf"}))
    assert response.status_code == 204, response.text
    return play(client, giver)["sent"][0]["id"]


def decision(client, key, mid, value):
    return post(client, key, "decision", id=mid, decision=value)


def jpeg():
    output = BytesIO()
    Image.new("RGB", (1700, 25)).save(output, "JPEG", exif=b"Exif\x00\x00private")
    return output.getvalue()


def submit(client, recipient, mid):
    assert decision(client, recipient, mid, "accept").status_code == 204
    result = client.post("/api/evidence/" + mid, headers=headers(recipient), content=jpeg())
    assert result.status_code == 204, result.text


def test_anonymous_note_and_catalog(client, pair):
    giver, recipient, outsider = pair
    note = dict(day=1, body="Enjoy!", sweet="coffee")
    assert post(client, giver, "notes", **note, sender="other").status_code == 422
    assert post(client, giver, "notes", **note).status_code == 204
    assert post(client, giver, "notes", **note).status_code == 409
    assert play(client, recipient)["received_notes"] == [note]
    assert not play(client, outsider)["received_notes"]
    selected = play(client, giver)["suggestion"]
    mid = offer(client, giver, catalog_id=selected)
    row = play(client, recipient)["received"][0]
    assert set(row) == {"id", "prompt", "day", "status", "rating"}
    assert set(row["prompt"]) == {"en", "es", "tr"}
    assert decision(client, recipient, mid, "protect").status_code == 204
    assert play(client, giver)["score"] == 1
    assert post(client, giver, "missions", day=1, attempt=2, catalog_id=selected).status_code == 422
    at(2, 21)
    assert play(client, recipient)["score"] == 2  # +5 compensation, -3 own inactivity
    assert play(client, giver)["score"] == 6  # +1 note, +5 compensation, no safety penalty


def test_evidence_and_mixed_limit(client, pair):
    giver, recipient, outsider = pair
    other = post(client, recipient, "rooms", **profile(1),
                 settings=SETTINGS | {"start_date": "2030-01-04"}).json()
    assert other.get("room_id")
    for _ in range(2):
        mid = offer(client, giver)
        assert decision(client, recipient, mid, "reject").status_code == 204
    for _ in range(3):
        mid = offer(client, giver)
        url = "/api/evidence/" + mid
        assert decision(client, giver, mid, "accept").status_code == 404
        assert client.post(url, headers=headers(recipient), content=jpeg()).status_code == 409
        assert decision(client, recipient, mid, "accept").status_code == 204
        assert client.post(url, headers=headers(recipient), content=b"<svg/>").status_code == 422
        assert client.post(url, headers=headers(recipient), content=jpeg()).status_code == 204
        assert client.post(url, headers=headers(recipient), content=jpeg()).status_code == 409
        assert client.get(url).status_code == 401
        assert client.get(url, headers=headers(outsider)).status_code == 404
        assert client.get(url, headers=headers(recipient | other)).status_code == 404
        assert client.get(url, headers=headers(recipient)).status_code == 200
        photo = client.get(url, headers=headers(giver))
        assert photo.headers["cache-control"] == "no-store"
        assert b"private" not in photo.content
        assert Image.open(BytesIO(photo.content)).width == 1600
        assert not play(client, giver)["next_attempt"]
        assert post(client, giver, "missions", day=1, attempt=4, custom="again").status_code == 409
        assert post(client, recipient, "rate", id=mid, rating=5).status_code == 404
        assert post(client, giver, "rate", id=mid, rating=6).status_code == 422
        assert post(client, giver, "rate", id=mid, rating=5).status_code == 204
        assert post(client, giver, "rate", id=mid, rating=1).status_code == 409
    assert play(client, giver)["score"] == 5
    assert play(client, recipient)["score"] == 15
    assert play(client, giver)["next_attempt"] is None


def test_declines_and_next_day(client, pair):
    giver, recipient, _ = pair
    for _ in range(3):
        mid = offer(client, giver)
        assert decision(client, recipient, mid, "reject").status_code == 204
    assert play(client, giver)["score"] == -2
    assert play(client, recipient)["score"] == -5
    assert post(client, giver, "missions", day=1, attempt=4, custom="more").status_code == 409
    at(2, 21)
    assert play(client, giver)["next_attempt"] == 1
    assert play(client, recipient)["score"] == -8
    assert post(client, giver, "notes", day=1, body="late").status_code == 409


def test_offline_and_final_settlement(client, pair, pool):
    giver, recipient, outsider = pair
    mid = offer(client, giver)
    submit(client, recipient, mid)
    offer(client, outsider)
    boundary = at(2, 21)
    run(pool, boundary)
    run(pool, boundary)
    assert play(client, recipient)["received"][0]["rating"] == 3
    with pool.connect() as db:
        assert db.scalars(select(score_events.c.amount).where(
            score_events.c.event == "missed_rating:" + mid)).all() == [-5]
    assert play(client, recipient)["score"] == 0
    assert play(client, outsider)["sent"][0]["status"] == "expired"
    assert post(client, giver, "rate", id=mid, rating=4).status_code == 409
    at(6, 14)
    last = offer(client, giver)
    assert decision(client, recipient, last, "accept").status_code == 204
    at(6, 15)
    assert post(client, giver, "notes", day=5, body="late").status_code == 409
    assert play(client, giver)["sent"][0]["status"] == "expired"
    assert me(client, giver)["state"] == "ended"
    assert play(client, recipient)["received"][0]["rating"] is None
    assert play(client, recipient)["score"] == 3  # 0, then three +2 days, then -3
    with pool.connect() as db:
        assert sorted(db.scalars(select(settlements.c.day))) == [1, 2, 3, 4, 5]


@pytest.mark.skipif(not POSTGRES, reason="requires PostgreSQL row locks")
def test_simultaneous_ratings(client, pair):
    giver, recipient, _ = pair
    mid = offer(client, giver)
    submit(client, recipient, mid)
    barrier = Barrier(2)

    def rate(value):
        barrier.wait(timeout=5)
        return post(client, giver, "rate", id=mid, rating=value).status_code

    with ThreadPoolExecutor(2) as workers:
        assert sorted(workers.map(rate, [4, 5])) == [204, 409]
    view = play(client, recipient)
    assert view["score"] == view["received"][0]["rating"] in (4, 5)
