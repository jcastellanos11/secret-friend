from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from io import BytesIO

from PIL import Image
import pytest
from sqlalchemy import func, select

from app.clock import utc_now
from app.main import app
from app.settle import run
from app.tables import score_events, settlements
from test_rooms import PASSWORD, POSTGRES, SETTINGS, original_pool, pool, client, lobby, appoint, headers, me, profile, register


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


def rate_photo(client, key, mission_id, rating):
    view = play(client, key)
    version = next((m["photo_revision"] for m in view["sent"] + view["received"] if m["id"] == mission_id), None)
    return post(client, key, "rate", id=mission_id, rating=rating, photo_revision=version)


def offer(client, giver, **choice):
    view = play(client, giver)
    response = post(client, giver, "missions", day=view["day"], attempt=view["next_attempt"],
                    **(choice or {"custom": "Find a leaf"}))
    assert response.status_code == 204, response.text
    return play(client, giver)["sent"][0]["id"]


def decision(client, key, mid, value):
    return post(client, key, "decision", id=mid, decision=value)


def jpeg(color="black"):
    output = BytesIO()
    Image.new("RGB", (1700, 25), color).save(output, "JPEG", exif=b"Exif\x00\x00private")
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
    assert play(client, giver)["sent_notes"] == [note]
    assert not play(client, outsider)["sent_notes"]
    assert play(client, recipient)["received_notes"] == [note]
    assert not play(client, outsider)["received_notes"]
    selected = play(client, giver)["suggestion"]
    mid = offer(client, giver, catalog_id=selected)
    row = play(client, recipient)["received"][0]
    assert set(row) == {"id", "prompt", "day", "status", "rating", "deadline", "photo_revision", "replace_until"}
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
    for index in range(3):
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
        assert Image.open(BytesIO(photo.content)).width == 1200
        assert play(client, giver)["next_attempt"] == (4 + index if index < 2 else None)
        assert rate_photo(client, recipient, mid, 5).status_code == 404
        assert rate_photo(client, giver, mid, 6).status_code == 422
        assert rate_photo(client, giver, mid, 5).status_code == 204
        assert rate_photo(client, giver, mid, 1).status_code == 409
    assert play(client, giver)["score"] == 5
    assert play(client, recipient)["score"] == 15
    assert play(client, giver)["next_attempt"] is None
    giver_id = me(client, giver)["me"]
    at(6, 17)
    winner = next(row for row in play(client, giver)["finale"]["standings"] if row["player"] == giver_id)
    generous, = [item for item in winner["award_results"] if item["category"] == "generous"]
    assert generous["winner"] and generous["metric"] == 5 and generous["points"] == 5


def test_parallel_assignments_release_declined_slots_and_keep_quota(client, pair):
    giver, recipient, _ = pair
    assert play(client, giver)["mission_limits"]["assigned"] == 0
    ids = []
    for count in range(1, 4):
        ids.append(offer(client, giver))
        view = play(client, giver)
        assert view["mission_limits"]["assigned"] == count
        assert view["mission_limits"]["assignment_block"] == ("missionAssignmentLimit" if count == 3 else None)
        if count == 2:
            assert decision(client, recipient, ids[0], "accept").status_code == 204
            assert play(client, giver)["next_attempt"] == 3
    assert play(client, giver)["next_attempt"] is None
    response = post(client, giver, "missions", day=1, attempt=4, custom="Too many")
    assert response.status_code == 409 and response.json()["detail"] == "missionAssignmentLimit"
    assert {mission["id"] for mission in play(client, recipient)["received"]} == set(ids)
    upload = client.post("/api/evidence/" + ids[0], headers=headers(recipient), content=jpeg())
    assert upload.status_code == 204
    assert decision(client, recipient, ids[1], "reject").status_code == 204
    view = play(client, giver)
    assert view["mission_limits"]["assigned"] == 2 and view["mission_limits"]["assignment_block"] is None
    assert view["next_attempt"] == 4
    replacement = offer(client, giver)
    submit(client, recipient, replacement)
    assert decision(client, recipient, ids[2], "protect").status_code == 204
    third = offer(client, giver)
    submit(client, recipient, third)
    assert play(client, recipient)["mission_limits"]["completions_left"] == 0
    for mid in (replacement, ids[0], third):
        assert rate_photo(client, giver, mid, 4).status_code == 204
    assert play(client, recipient)["score"] == 12


def test_parallel_carryover_allows_more_than_three_completions_but_limits_rejections(client, pair):
    giver, recipient, host = pair
    at(2, 20)
    old = [offer(client, giver) for _ in range(3)]
    at(2, 21)
    new = [offer(client, giver) for _ in range(3)]
    assert decision(client, recipient, new[0], "accept").status_code == 204
    for mid in old:
        submit(client, recipient, mid)
    assert play(client, recipient)["mission_limits"]["completions_left"] == 3
    for _ in range(3):
        offer(client, host)
    assert play(client, host)["next_attempt"] is None
    rid = me(client, recipient)["me"]
    assert post(client, host, "bonus-missions", player_id=rid, custom="Extra").status_code == 204
    assert play(client, host)["mission_limits"]["assigned"] == 3
    bonus, = play(client, recipient)["bonus"]
    assert client.post("/api/bonus-evidence/" + bonus["id"], headers=headers(recipient), content=jpeg()).status_code == 204
    review, = play(client, host)["bonus_reviews"]
    assert post(client, host, "bonus-evaluate", id=review["id"], rating=4).status_code == 204
    # The previously accepted ordinary mission remains usable after all four submissions.
    path = "/api/evidence/" + new[0]
    assert client.post(path, headers=headers(recipient), content=jpeg()).status_code == 204
    assert client.post(path, headers=headers(recipient), content=jpeg()).status_code == 409
    before = play(client, recipient)["score"]
    assert rate_photo(client, giver, new[0], 5).status_code == 204
    assert play(client, recipient)["score"] == before + 5
    # Use the two ordinary replacement slots and keep an outstanding mission after the third rejection.
    for mid in new[1:]:
        assert decision(client, recipient, mid, "reject").status_code == 204
    replacements = [offer(client, giver) for _ in range(2)]
    assert decision(client, recipient, replacements[0], "reject").status_code == 204
    view = play(client, giver)
    assert view["next_attempt"] is None and view["mission_limits"]["assigned"] == 2
    assert view["mission_limits"]["assignment_block"] == "missionRecipientRejectionLimit"
    response = post(client, giver, "missions", day=2, attempt=6, custom="Blocked by rejections")
    assert response.status_code == 409 and response.json()["detail"] == "missionRecipientRejectionLimit"
    assert play(client, recipient)["mission_limits"]["rejections_left"] == 0
    response = decision(client, recipient, replacements[1], "reject")
    assert response.status_code == 409 and response.json()["detail"] == "missionRejectionLimit"
    assert decision(client, recipient, replacements[1], "protect").status_code == 204


def test_expelled_giver_settles_all_parallel_submissions(client, pair):
    giver, recipient, host = pair
    mids = [offer(client, giver) for _ in range(3)]
    for mid in mids[:2]:
        submit(client, recipient, mid)
    assert post(client, recipient, "reports", kind="mission", ref=mids[2], reason="unsafe").status_code == 204
    case, = play(client, host)["cases"]
    assert post(client, host, "resolve", id=case["id"], action="expel", confirmed=True).status_code == 204
    view = play(client, recipient)
    assert {m["id"]: m["status"] for m in view["received"]} == {
        mids[0]: "auto_rated", mids[1]: "auto_rated", mids[2]: "protected",
    }
    assert view["score"] == 6


def test_evidence_replacement_is_atomic_and_preserves_deadlines(client, pair, pool, monkeypatch):
    from app import game
    from app.tables import notifications

    giver, recipient, outsider = pair
    at(2, 20)
    mid = offer(client, giver)
    submit(client, recipient, mid)
    original, = play(client, recipient)["received"]
    path = "/api/evidence/" + mid
    old_photo = client.get(path, headers=headers(giver)).content
    assert original["replace_until"] == original["deadline"] == "2030-01-03T08:00:00Z"
    at(2, 21)  # Previously published photos must use a new gallery ID when replaced.
    old_id = play(client, outsider)["gallery"][0]["id"]
    assert client.post(path + "/replace", headers=headers(outsider), content=jpeg("red")).status_code == 404
    assert client.post(path + "/replace", headers=headers(recipient), content=b"not an image").status_code == 422
    assert client.get(path, headers=headers(giver)).content == old_photo

    def fail_after_write(*args):
        raise RuntimeError("Simulated storage failure")

    with monkeypatch.context() as patch:
        patch.setattr(game, "remove_photo_interactions", fail_after_write)
        with pytest.raises(RuntimeError, match="storage failure"):
            client.post(path + "/replace", headers=headers(recipient), content=jpeg("red"))
    assert client.get(path, headers=headers(giver)).content == old_photo
    assert client.get("/api/gallery/" + old_id, headers=headers(outsider)).content == old_photo

    assert client.post(path + "/replace", headers=headers(recipient), content=jpeg("red")).status_code == 204
    current, = play(client, recipient)["received"]
    assert current["photo_revision"] != original["photo_revision"]
    assert current == original | {"photo_revision": current["photo_revision"]}
    new_photo = client.get(path, headers=headers(giver)).content
    assert new_photo != old_photo and b"private" not in new_photo
    assert client.get("/api/gallery/" + old_id, headers=headers(outsider)).status_code == 404
    assert client.get("/api/gallery/" + old_id + "/thumbnail", headers=headers(outsider)).status_code == 404
    published, = play(client, outsider)["gallery"]
    assert published["day"] == 1 and published["id"] != old_id
    assert client.get("/api/gallery/" + published["id"], headers=headers(outsider)).content == new_photo
    preview = client.get("/api/gallery/" + published["id"] + "/thumbnail", headers=headers(outsider))
    assert Image.open(BytesIO(preview.content)).getpixel((1, 1))[0] > 200
    stale = post(client, giver, "rate", id=mid, rating=5, photo_revision=original["photo_revision"])
    assert stale.status_code == 409 and stale.json()["detail"] == "photo_changed"
    assert post(client, giver, "rate", id=mid, rating=5).status_code == 409
    assert rate_photo(client, giver, mid, 4).status_code == 204
    assert client.post(path + "/replace", headers=headers(recipient), content=jpeg("blue")).status_code == 409
    assert post(client, recipient, "withdraw", id=mid).status_code == 204
    assert client.get(path, headers=headers(giver)).status_code == 404
    assert play(client, recipient)["received"][0]["rating"] == 4
    with pool.connect() as db:
        assert db.scalars(select(score_events.c.amount).where(score_events.c.event == "rate:" + mid)).all() == [4]
        assert db.scalars(select(notifications.c.kind).where(notifications.c.event_key == mid,
                          notifications.c.kind == "mission_completed")).all() == ["mission_completed"]


def test_evidence_replacement_checks_original_deadline_and_moderation(client, pair):
    giver, recipient, _ = pair
    mid = offer(client, giver)
    at(2, 11)
    submit(client, recipient, mid)
    path = "/api/evidence/" + mid
    assert play(client, recipient)["received"][0]["replace_until"] == "2030-01-02T12:00:00Z"
    assert post(client, giver, "reports", kind="photo", ref=mid).status_code == 204
    assert client.post(path + "/replace", headers=headers(recipient), content=jpeg("red")).status_code == 409
    at(2, 12)
    current, = play(client, recipient)["received"]
    assert current["status"] == "submitted" and current["replace_until"] is None
    assert current["deadline"] == "2030-01-02T23:00:00Z"
    response = client.post(path + "/replace", headers=headers(recipient), content=jpeg("red"))
    assert response.status_code == 409 and response.json()["detail"] == "replacement_closed"
    assert post(client, recipient, "withdraw", id=mid).status_code == 204
    assert play(client, recipient)["received"][0]["status"] == "expired"
    assert client.post(path, headers=headers(recipient), content=jpeg()).status_code == 409


def test_evidence_rating_during_upload_preserves_original(client, pair, monkeypatch):
    from starlette.concurrency import run_in_threadpool
    from app import game

    giver, recipient, _ = pair
    mid = offer(client, giver)
    submit(client, recipient, mid)
    path = "/api/evidence/" + mid
    original = client.get(path, headers=headers(giver)).content
    read_evidence = game.read_evidence

    async def evaluate_during_upload(request):
        images = await read_evidence(request)
        response = await run_in_threadpool(rate_photo, client, giver, mid, 5)
        assert response.status_code == 204
        return images

    monkeypatch.setattr(game, "read_evidence", evaluate_during_upload)
    response = client.post(path + "/replace", headers=headers(recipient), content=jpeg("red"))
    assert response.status_code == 409
    assert client.get(path, headers=headers(giver)).content == original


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
            score_events.c.event == "missed_rating:" + mid)).all() == [-2]
    assert play(client, recipient)["score"] == 0
    assert play(client, outsider)["sent"][0]["status"] == "expired"
    assert rate_photo(client, giver, mid, 4).status_code == 409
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
def test_simultaneous_assignment_cannot_overfill_last_slot(client, pair, pool):
    from app.tables import missions, notifications

    giver, _, _ = pair
    offer(client, giver)
    offer(client, giver)
    barrier = Barrier(3)

    def assign(attempt):
        barrier.wait(timeout=5)
        return post(client, giver, "missions", day=1, attempt=attempt, custom="Last slot").status_code

    with ThreadPoolExecutor(max_workers=3) as workers:
        assert sorted(workers.map(assign, (3, 3, 4))) == [204, 409, 409]
    with pool.connect() as db:
        assert sorted(db.scalars(select(missions.c.attempt))) == [1, 2, 3]
        assert len(db.scalars(select(score_events.c.event).where(score_events.c.event.startswith("assign:"))).all()) == 3
        assert len(db.scalars(select(notifications.c.id).where(notifications.c.kind == "mission_assigned")).all()) == 3


@pytest.mark.skipif(not POSTGRES, reason="requires PostgreSQL row locks")
def test_simultaneous_ratings(client, pair):
    giver, recipient, _ = pair
    mid = offer(client, giver)
    submit(client, recipient, mid)
    barrier = Barrier(2)

    def rate(value):
        barrier.wait(timeout=5)
        return rate_photo(client, giver, mid, value).status_code

    with ThreadPoolExecutor(2) as workers:
        assert sorted(workers.map(rate, [4, 5])) == [204, 409]
    view = play(client, recipient)
    assert view["score"] == view["received"][0]["rating"] in (4, 5)


@pytest.mark.skipif(not POSTGRES, reason="requires PostgreSQL row locks")
def test_gallery_and_notifications_do_not_wait_for_write_locks(client, pair, pool):
    from app.tables import accounts, rooms

    giver, recipient, _ = pair
    mid = offer(client, giver)
    submit(client, recipient, mid)
    at(2, 21)
    pid = play(client, giver)["gallery"][0]["id"]
    paths = ("/api/gallery", "/api/gallery/feed", f"/api/gallery/{pid}", f"/api/evidence/{mid}", "/api/notifications")

    def read_all():
        return [client.get(path, headers=headers(giver)).status_code for path in paths]

    with ThreadPoolExecutor(max_workers=1) as workers, pool.begin() as db:
        db.execute(select(rooms.c.id).where(rooms.c.id == giver["room_id"]).with_for_update()).one()
        db.execute(select(accounts.c.id).where(accounts.c.username == giver["username"]).with_for_update()).one()
        assert workers.submit(read_all).result(timeout=5) == [200] * len(paths)


@pytest.mark.skipif(not POSTGRES, reason="requires PostgreSQL row locks")
def test_concurrent_rollover_issues_compensation_and_scores_once(client, pair, pool):
    from app.tables import compensation_batches, compensation_missions, notifications

    giver, recipient, host = pair
    activate_compensation(pool, at(1))
    at(2)
    mid = offer(client, giver)
    submit(client, recipient, mid)
    now = at(2, 21)
    barrier = Barrier(3)

    def refresh(key):
        barrier.wait(timeout=5)
        assert play(client, key)["day"] == 2

    def settle():
        barrier.wait(timeout=5)
        run(pool, now)

    with ThreadPoolExecutor(max_workers=3) as workers:
        for future in (workers.submit(refresh, giver), workers.submit(refresh, host), workers.submit(settle)):
            future.result(timeout=10)
    with pool.connect() as db:
        assert db.scalars(select(settlements.c.day)).all() == [1]
        assert db.scalars(select(compensation_batches.c.source_day)).all() == [1]
        assert len(db.execute(select(compensation_missions)).all()) == 11
        assert len(db.scalars(select(notifications.c.id).where(notifications.c.kind == "compensation_available")).all()) == 4
        assert db.scalars(select(score_events.c.amount).where(score_events.c.event == f"rate:{mid}")).all() == [3]
        assert sorted(db.scalars(select(score_events.c.amount).where(score_events.c.event == "missed_assignment"))) == [-3] * 3


def test_gallery_release_privacy_and_removal(client, pair, pool):
    from app.tables import evidence
    giver, receiver, host = pair
    mid = offer(client, giver)
    submit(client, receiver, mid)
    assert rate_photo(client, giver, mid, 5).status_code == 204
    with pool.connect() as db:
        pid = db.scalar(select(evidence.c.photo_id))
    path = "/api/gallery/" + pid
    at(2, 20)
    assert not play(client, host)["gallery"]
    assert client.get(path, headers=headers(host)).status_code == 404
    assert client.get(path + "/thumbnail", headers=headers(host)).status_code == 404
    at(2, 21)
    row, = play(client, host)["gallery"]
    assert row == dict(id=pid, day=1, avatar="🦊", nickname=me(client, giver)["recipient"]["nickname"])
    assert pid != mid and client.get(path, headers=headers(host)).status_code == 200
    preview = client.get(path + "/thumbnail", headers=headers(host))
    assert preview.status_code == 200 and preview.headers["cache-control"] == "no-store"
    assert Image.open(BytesIO(preview.content)).width == 400 and b"private" not in preview.content
    assert client.get(path + "/thumbnail").status_code == 401
    assert client.get("/api/gallery", headers={"X-Room-Id": host["room_id"]}).status_code == 401
    other = post(client, host, "rooms", **profile(1), settings=SETTINGS | {"start_date": "2030-01-05"}).json()
    assert client.get(path, headers=headers(host | other)).status_code == 404
    assert client.get(path + "/thumbnail", headers=headers(host | other)).status_code == 404
    assert client.get("/api/gallery", headers=headers(host | other)).json() == []
    assert post(client, host | other, "reports", kind="photo", ref=pid).status_code == 404
    at(3, 21)
    assert play(client, giver)["gallery"] == [row]
    assert post(client, giver, "reports", kind="photo", ref=pid).status_code == 204
    assert client.get(path, headers=headers(host)).status_code == 404
    assert client.get(path + "/thumbnail", headers=headers(host)).status_code == 404
    assert client.get("/api/gallery", headers=headers(host)).json() == []
    case, = play(client, host)["cases"]
    review = "/api/reports/" + case["id"]
    assert client.get(review, headers=headers(giver)).status_code == 404
    assert client.get(review, headers=headers(host)).status_code == 200
    assert post(client, host, "resolve", id=case["id"], action="remove").status_code == 204
    assert client.get(review, headers=headers(host)).status_code == 404
    assert not play(client, host)["gallery"]
    with pool.connect() as db:
        assert not db.scalar(select(evidence.c.photo_id))


def test_home_can_skip_gallery_query(client, pair, monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("Home should not query the gallery")

    monkeypatch.setattr("app.game.gallery", fail)
    response = client.get("/api/me?include_gallery=false", headers=headers(pair[0]))
    assert response.status_code == 200 and response.json()["play"]["gallery"] == []


def test_gallery_maintenance_backs_up_legacy_bytes_and_preserves_photo_references(client, pair, pool, tmp_path, monkeypatch):
    from app.optimize_gallery import optimize, private_backup_directory
    from app.tables import evidence, gallery_comments, gallery_reactions

    giver, recipient, viewer = pair
    mid = offer(client, giver)
    submit(client, recipient, mid)
    original = jpeg("red")
    with pool.begin() as db:
        pid = db.scalar(select(evidence.c.photo_id).where(evidence.c.mission_id == mid))
        db.execute(evidence.update().where(evidence.c.mission_id == mid)
                   .values(jpeg=original, thumbnail=None, image_version=None))
    at(2, 21)
    path = "/api/gallery/" + pid
    assert Image.open(BytesIO(client.get(path + "/thumbnail", headers=headers(viewer)).content)).width == 400
    assert post(client, viewer, "gallery/react", id=pid, reaction="heart").status_code == 200
    assert post(client, viewer, "gallery/comment", id=pid, body="Nice photo").status_code == 200
    with pool.connect() as db:
        original_rows = [db.execute(select(table)).all() for table in (gallery_reactions, gallery_comments, score_events)]
    report = optimize(pool, "preview", batch_size=1)
    assert report["needs_thumbnail"] == 1 and report["potential_savings_bytes"] > 0
    with monkeypatch.context() as patch:
        patch.setattr("app.optimize_gallery.sanitize", lambda value: value + b"larger")
        unhelpful = optimize(pool, "preview", batch_size=1)
        assert unhelpful["no_compression_benefit"] == 1 and unhelpful["potential_savings_bytes"] == 0
    with pool.connect() as db:
        assert db.scalar(select(evidence.c.thumbnail)) is None
        assert db.scalar(select(evidence.c.jpeg)) == original
    with pytest.raises(ValueError, match="backup directory"):
        optimize(pool, "apply", batch_size=1)

    backup_path = tmp_path / "backups"
    backup_path.mkdir(mode=0o700)
    with private_backup_directory(backup_path) as backup:
        assert optimize(pool, "apply", batch_size=1, backup_dir=backup)["updated"] == 1
        assert optimize(pool, "apply", batch_size=1, backup_dir=backup)["updated"] == 0
    saved, = backup_path.iterdir()
    assert saved.read_bytes() == original and saved.stat().st_mode & 0o777 == 0o600
    check = optimize(pool, "verify", batch_size=1)
    assert check["already_processed"] == 1 and check["needs_thumbnail"] == check["invalid"] == 0
    photo, = client.get("/api/gallery/feed", headers=headers(viewer)).json()
    assert photo["id"] == pid and photo["image_version"] and photo["reaction"] == "heart"
    with pool.connect() as db:
        assert [db.execute(select(table)).all() for table in (gallery_reactions, gallery_comments, score_events)] == original_rows


def test_photo_upload_never_upscales():
    from app.photos import evidence_images

    source = BytesIO()
    Image.new("RGB", (101, 67)).save(source, "PNG")
    images = evidence_images(source.getvalue())
    assert Image.open(BytesIO(images.jpeg)).size == (101, 67)
    assert Image.open(BytesIO(images.thumbnail)).size == (101, 67)


def test_protected_report_and_warning(client, pair):
    giver, receiver, host = pair
    mid = offer(client, giver, custom="User0 do this")
    report = dict(kind="mission", ref=mid, reason="unsafe")
    assert post(client, host, "reports", **report).status_code == 404
    assert post(client, receiver, "reports", **report).status_code == 204
    assert play(client, giver)["score"] == 0
    case, = play(client, host)["cases"]
    assert case == dict(id=case["id"], kind="mission", reason="unsafe", content={"custom": "••• do this"})
    assert case["id"] != mid
    resolution = dict(id=case["id"], action="warn")
    assert post(client, receiver, "resolve", **resolution).status_code == 403
    assert post(client, host, "resolve", **resolution).status_code == 204
    assert post(client, host, "resolve", **resolution).status_code == 403
    assert play(client, giver)["warnings"] == ["unsafe"]
    assert play(client, giver)["next_attempt"] == 2
    assert decision(client, receiver, mid, "accept").status_code == 409
    at(2, 21)
    assert play(client, receiver)["score"] == 2
    assert play(client, giver)["score"] == 5


@pytest.mark.parametrize("both_involved", [False, True])
def test_conflict_delegation_and_dismissal(client, monkeypatch, both_involved):
    keys, _ = lobby(client)
    appoint(client, keys)
    host, mod = keys[:2]
    ids = [me(client, key)["me"] for key in keys]
    if not both_involved:
        ids[1], ids[2] = ids[2], ids[1]
    draw = dict(zip(ids, ids[1:] + ids[:1]))
    monkeypatch.setattr("app.rooms.draw", lambda players: [draw[p] for p in players])
    assert post(client, host, "draw").status_code == 204
    at(2)
    mid = offer(client, host)
    receiver = keys[int(me(client, host)["recipient"]["nickname"][-1])]
    assert post(client, receiver, "reports", kind="mission", ref=mid).status_code == 204
    assert not play(client, host)["cases"]
    assert (receiver == mod) == both_involved
    if both_involved:
        assert not play(client, mod)["cases"]
        assert play(client, host)["score"] == 0
        return
    case, = play(client, mod)["cases"]
    args = dict(id=case["id"], action="dismiss")
    assert post(client, host, "resolve", **args).status_code == 403
    assert post(client, mod, "resolve", **args).status_code == 204
    assert post(client, mod, "resolve", **args).status_code == 403
    assert play(client, host)["score"] == 1
    assert play(client, receiver)["received"][0]["status"] == "protected"


def test_suppressed_evidence_and_cleanup(client, pair, pool):
    from app.tables import evidence
    giver, receiver, host = pair
    mid = offer(client, giver)
    submit(client, receiver, mid)
    assert post(client, giver, "reports", kind="photo", ref=mid).status_code == 204
    assert client.get("/api/evidence/" + mid, headers=headers(giver)).status_code == 404
    assert rate_photo(client, giver, mid, 1).status_code == 409
    run(pool, at(2, 21))
    assert play(client, giver)["score"] == 6
    assert play(client, receiver)["score"] == 0
    assert not play(client, host)["gallery"]
    case, = play(client, host)["cases"]
    assert post(client, host, "resolve", id=case["id"], action="dismiss").status_code == 204
    assert play(client, host)["gallery"]
    run(pool, datetime(2030, 2, 7, tzinfo=timezone.utc))
    with pool.connect() as db:
        assert not db.scalar(select(evidence.c.photo_id))


def test_expulsion_suspends_only_two_edges(client, pair, pool):
    from app.tables import assignments
    giver, receiver, host = pair
    mid = offer(client, giver)
    submit(client, receiver, mid)
    assert post(client, giver, "notes", day=1, body="Test").status_code == 204
    assert post(client, receiver, "reports", kind="note", ref="1").status_code == 204
    assert not play(client, receiver)["received_notes"]
    case, = play(client, host)["cases"]
    args = dict(id=case["id"], action="expel")
    assert post(client, host, "resolve", **args).status_code == 422
    assert post(client, host, "resolve", **args, confirmed=True).status_code == 204
    assert client.get("/api/account", headers=headers(giver)).status_code == 401
    assert play(client, receiver)["score"] == 3
    fresh = client.post("/api/login", json=dict(username=giver["username"], password=PASSWORD)).json()
    assert client.get("/api/me", headers=headers(giver | fresh)).status_code == 403
    assert not client.get("/api/account", headers=headers(fresh)).json()["rooms"]
    # A reciprocal draw suspends both roles of the same neighbor.
    if me(client, receiver)["recipient"] is None:
        assert post(client, receiver, "notes", day=1, body="blocked").status_code == 409
        assert post(client, receiver, "missions", day=1, attempt=1, custom="blocked").status_code == 409
    else:
        assert play(client, receiver)["next_attempt"] == 1
    run(pool, at(3, 21))
    with pool.connect() as db:
        pairs = db.execute(select(assignments)).all()
        assert len(pairs) == 4 and sum(p.suspended for p in pairs) == 2
        events = db.execute(select(score_events)).all()
        for p in pairs:
            if p.suspended:
                assert not any((e.player_id == p.giver and e.event == "missed_assignment")
                               or (e.player_id == p.recipient and e.event == "no_mission") for e in events)


def test_owner_withdrawal_at_final_cutoff(client, pair):
    giver, receiver, host = pair
    at(6, 14)
    mid = offer(client, giver)
    submit(client, receiver, mid)
    assert post(client, host, "withdraw", id=mid).status_code == 404
    assert not play(client, host)["gallery"]
    at(6, 15)
    item, = play(client, host)["gallery"]
    assert item["day"] == 5
    assert post(client, receiver, "withdraw", id=mid).status_code == 204
    assert client.get("/api/gallery/" + item["id"], headers=headers(host)).status_code == 404
    assert client.get("/api/evidence/" + mid, headers=headers(giver)).status_code == 404
    assert play(client, receiver)["received"][0]["rating"] == 3


@pytest.mark.parametrize(("activity_close", "utc_close"), [("18:00", "15:00"), ("17:45", "14:45")])
def test_final_gallery_publishes_at_activity_close_before_reveal(client, pair, pool, activity_close, utc_close):
    from datetime import time, timedelta
    from app.moderation import compensation_gallery_id
    from app.tables import evidence, finals, rooms

    giver, receiver, viewer = pair
    activate_compensation(pool, at(1))
    with pool.begin() as db:
        db.execute(rooms.update().where(rooms.c.id == giver["room_id"])
                   .values(vote_time=time.fromisoformat(activity_close), vote_close_time=time(19)))

    def freeze(now):
        app.dependency_overrides[utc_now] = lambda: now

    def feed():
        response = client.get("/api/gallery/feed", headers=headers(viewer))
        assert response.status_code == 200
        return [(photo["id"], photo["day"]) for photo in response.json()]

    def photo_status(photo_id, variant=""):
        return client.get("/api/gallery/" + photo_id + variant, headers=headers(viewer)).status_code

    # Day 4 still publishes at midnight. Give the final-day offers before the compensation checkpoint.
    at(5, 20)
    previous = offer(client, giver)
    submit(client, receiver, previous)
    assert feed() == []
    at(6, 8)
    rated, pending, late = [offer(client, giver) for _ in range(3)]
    assert decision(client, receiver, late, "accept").status_code == 204
    at(6, 14)
    submit(client, receiver, rated)
    submit(client, receiver, pending)
    assert rate_photo(client, giver, rated, 5).status_code == 204
    room_view = me(client, receiver)
    compensation = [item["id"] for item in room_view["play"]["compensation"]
                    if item["day"] == 5 and item["status"] == "offered"]
    assert len(compensation) == 2
    assert upload_compensation(client, receiver, compensation[0]).status_code == 204
    with pool.connect() as db:
        photo_ids = dict(db.execute(select(evidence.c.mission_id, evidence.c.photo_id)).all())
    final_ids = {photo_ids[rated], photo_ids[pending], compensation_gallery_id(compensation[0])}

    closes = datetime.fromisoformat(f"2030-01-06T{utc_close}:00+00:00")
    freeze(closes - timedelta(microseconds=1))
    assert feed() == [(photo_ids[previous], 4)]
    for photo_id in final_ids:
        assert photo_status(photo_id) == photo_status(photo_id, "/thumbnail") == 404
        assert post(client, viewer, "gallery/react", id=photo_id, reaction="heart").status_code == 404

    # Read at the deadline before a dashboard request or scheduler pass can settle the day.
    freeze(closes)
    published = feed()
    assert published[0] == (photo_ids[previous], 4)
    assert len(published) == 4 and set(published[1:]) == {(photo_id, 5) for photo_id in final_ids}
    with pool.connect() as db:
        assert db.scalar(select(settlements.c.day).where(
            settlements.c.room_id == giver["room_id"], settlements.c.day == 5)) is None
    for photo_id in final_ids:
        assert photo_status(photo_id) == photo_status(photo_id, "/thumbnail") == 200
        assert post(client, viewer, "gallery/react", id=photo_id, reaction="heart").status_code == 200

    # Scheduled settlement works without a connected gameplay client and leaves the feed stable on retries.
    run(pool, closes)
    after = closes + timedelta(minutes=1)
    run(pool, after)
    freeze(after)
    assert feed() == published
    response = client.post("/api/evidence/" + late, headers=headers(receiver), content=jpeg())
    assert response.status_code == 409
    assert upload_compensation(client, receiver, compensation[1]).status_code == 409
    with pool.connect() as db:
        assert db.scalars(select(settlements.c.day).where(
            settlements.c.room_id == giver["room_id"], settlements.c.day == 5)).all() == [5]
        assert db.scalar(select(finals.c.room_id).where(finals.c.room_id == giver["room_id"])) is None
    player_id = room_view["me"]
    assert post(client, viewer, "vote", favorite=player_id).status_code == 204
    at(6, 16)  # 19:00 in Istanbul, the configured voting close.
    assert post(client, viewer, "vote", favorite=None).status_code == 409
    assert feed() == published
    reveal = at(6, 17)
    run(pool, reveal)
    result = next(row for row in play(client, viewer)["finale"]["standings"] if row["player"] == player_id)
    assert result["completed"] == 4 and result["mean_rating"] == 5
    assert {"favorite", "loved"} <= set(result["awards"]) and "brave" not in result["awards"]
    assert feed() == published


def test_private_editable_ballot_and_exact_reveal(client, pair, pool):
    from app.tables import finals
    giver, receiver, host = pair
    g, r, h = [me(client, k)["me"] for k in pair]
    at(5, 20)  # Before final-day midnight in Istanbul
    assert play(client, receiver)["finale"] is None
    assert post(client, receiver, "vote", guess=g).status_code == 409
    at(5, 21)  # Final-day midnight in Istanbul
    assert post(client, receiver, "vote", guess=r).status_code == 422
    assert post(client, receiver, "vote", favorite=r).status_code == 422
    assert post(client, receiver, "vote", guess="b" * 32).status_code == 422
    assert post(client, receiver, "vote", guess=h).status_code == 204
    assert post(client, receiver, "vote", guess=g, favorite=h).status_code == 204
    assert post(client, giver, "vote", guess=None, favorite=None).status_code == 204
    at(6, 15)  # Activity settles independently at 18:00 in Istanbul
    before = play(client, receiver)
    assert before["finale"]["ballot"] == {"guess": g, "favorite": h}
    assert before["score"] == 10 and before["finale"]["standings"] is None
    assert play(client, host)["finale"]["ballot"] is None
    assert play(client, host)["finale"]["standings"] is None
    deadline = at(6, 17)
    run(pool, deadline)
    run(pool, deadline)
    assert post(client, receiver, "vote", guess=h).status_code == 409
    result = play(client, host)["finale"]
    assert result["ballot"] is None and not result["voting"]
    rows = result["standings"]
    assert [p["rank"] for p in rows] == [1, 2, 3, 4]
    assert [p["score"] for p in rows] == [20, 15, 10, 0]
    by_id = {p["player"]: p for p in rows}
    assert by_id[g]["recipient"] == r and by_id[r]["score"] == 20
    assert by_id[h]["awards"] == ["favorite"]
    assert "disguise" not in by_id[g]["awards"] and "busted" not in by_id[g]["awards"]
    assert play(client, giver)["score"] == 0
    with pool.connect() as db:
        assert len(db.execute(select(finals)).all()) == 1
        assert sorted(db.scalars(select(score_events.c.amount).where(
            score_events.c.event.in_(["solver", "discovered"])))) == [-10, 10]


def test_suspended_vote_and_expelled_voter(client, pair):
    giver, receiver, host = pair
    g, r, h = [me(client, k)["me"] for k in pair]
    completed = offer(client, giver)
    submit(client, receiver, completed)
    assert rate_photo(client, giver, completed, 5).status_code == 204
    mid = offer(client, giver)
    assert post(client, receiver, "reports", kind="mission", ref=mid).status_code == 204
    at(6, 15)
    assert post(client, receiver, "vote", guess=g, favorite=g).status_code == 204
    assert post(client, giver, "vote", favorite=h).status_code == 204
    case, = play(client, host)["cases"]
    assert post(client, host, "resolve", id=case["id"], action="expel", confirmed=True).status_code == 204
    view = play(client, receiver)
    assert not view["finale"]["can_guess"]
    assert post(client, receiver, "vote", guess=h).status_code == 422
    assert post(client, receiver, "vote", favorite=h).status_code == 204
    at(6, 17)
    rows = play(client, receiver)["finale"]["standings"]
    assert len(rows) == 3 and all(g not in [p["recipient"], p["player"]] for p in rows)
    innocent = next(p for p in rows if p["player"] == r)
    assert innocent["score"] == view["score"] and innocent["completed"] == 1
    assert not {"solver", "coolest", "creative", "brave"} & set(innocent["awards"])
    assert next(p for p in rows if p["player"] == h)["favorites"] == 1


def test_meeting_album_windows_permissions_and_retention(client, pair, pool):
    from app.tables import meeting_photos
    giver, receiver, host = pair
    other = post(client, host, "rooms", **profile(1), settings=SETTINGS | {"start_date": "2030-01-05"}).json()
    def upload():
        return client.post("/api/meeting", headers=headers(receiver), content=jpeg())
    at(6, 14)
    mid = offer(client, giver)
    submit(client, receiver, mid)
    assert upload().status_code == 409
    at(6, 15)
    before = play(client, receiver)["score"]
    assert client.post("/api/meeting", headers=headers(receiver), content=b"bad").status_code == 422
    assert upload().status_code == 204
    daily, photo = play(client, host)["gallery"]
    assert daily["day"] == 5 and photo["day"] is None
    path = "/api/gallery/" + photo["id"]
    result = client.get(path, headers=headers(host))
    assert result.status_code == 200 and b"private" not in result.content
    assert client.get(path, headers=headers(host | other)).status_code == 404
    assert post(client, host, "withdraw", id=photo["id"]).status_code == 404
    assert post(client, giver, "reports", kind="photo", ref=photo["id"]).status_code == 204
    assert client.get(path, headers=headers(host)).status_code == 404
    case, = play(client, host)["cases"]
    assert client.get("/api/reports/" + case["id"], headers=headers(host)).status_code == 200
    assert post(client, host, "resolve", id=case["id"], action="remove").status_code == 204
    assert client.get(path, headers=headers(host)).status_code == 404
    at(6, 20)
    assert upload().status_code == 204
    new = play(client, receiver)["gallery"][-1]
    assert post(client, receiver, "withdraw", id=new["id"]).status_code == 204
    assert upload().status_code == 204
    at(6, 21)
    assert upload().status_code == 409
    view = play(client, receiver)
    own = next(row for row in view["finale"]["standings"] if row["player"] == me(client, receiver)["me"])
    assert own["awards"] == ["brave"]
    assert view["score"] == before + 5 and not view["finale"]["can_upload"]
    expiry = datetime(2030, 2, 5, 17, tzinfo=timezone.utc)
    run(pool, expiry)
    app.dependency_overrides[utc_now] = lambda: expiry
    assert not play(client, host)["gallery"]
    assert not play(client, receiver)["finale"]["album_open"]
    assert client.get("/api/gallery/" + view["gallery"][-1]["id"], headers=headers(host)).status_code == 404
    with pool.connect() as db:
        assert not db.scalar(select(meeting_photos.c.id))


def test_award_statistics_from_play_and_shared_favorite(client, pair, pool):
    from app.tables import rooms
    giver, receiver, host = pair
    with pool.begin() as db:
        db.execute(rooms.update().where(rooms.c.id == giver["room_id"]).values(teasing=True))
    g, r, h = [me(client, k)["me"] for k in pair]
    assert post(client, giver, "notes", day=1, body="Good morning").status_code == 204
    assert decision(client, receiver, offer(client, giver), "reject").status_code == 204
    submit(client, receiver, offer(client, giver))  # Fallback excluded from mean.
    at(3)
    mid = offer(client, giver)
    submit(client, receiver, mid)
    assert rate_photo(client, giver, mid, 5).status_code == 204
    at(4)
    assert decision(client, receiver, offer(client, giver), "accept").status_code == 204
    at(5)
    offer(client, giver)  # Unanswered, not an unfinished acceptance.
    at(6, 15)
    assert post(client, receiver, "vote", guess=g, favorite=h).status_code == 204
    assert post(client, giver, "vote", favorite=r).status_code == 204
    at(6, 17)
    rows = play(client, host)["finale"]["standings"]
    by_id = {p["player"]: p for p in rows}
    assert by_id[r]["mean_rating"] == 5 and by_id[r]["completed"] == 2
    assert by_id[r]["unfinished"] == 1 and by_id[g]["committed_days"] == 0
    assert {"favorite", "chicken"} <= set(by_id[r]["awards"])
    assert not {"brave", "generous"} & set(by_id[r]["awards"])
    assert "custom_creative" in by_id[g]["awards"]
    assert "favorite" in by_id[h]["awards"]
    for candidate in (r, h):
        nomination, = [item for item in by_id[candidate]["award_results"] if item["category"] == "favorite"]
        assert nomination == dict(category="favorite", kind="positive", rank=1, metric=1, winner=True, points=5)
    assert all(nomination["points"] == 0 for row in rows for nomination in row["award_results"]
               if nomination["kind"] == "joke")


def test_safety_cancellation_is_not_a_rejection_or_creative_offer(client, pair, pool):
    from app.tables import rooms

    giver, receiver, host = pair
    with pool.begin() as db:
        db.execute(rooms.update().where(rooms.c.id == giver["room_id"]).values(teasing=True))
    assert decision(client, receiver, offer(client, giver), "protect").status_code == 204
    offer(client, host)
    g = me(client, giver)["me"]
    at(6, 17)
    rows = play(client, host)["finale"]["standings"]
    assert all("chicken" not in row["awards"] and row["declined"] == 0 for row in rows)
    giver_row = next(row for row in rows if row["player"] == g)
    assert giver_row["assigned"] == 0 and "custom_creative" not in giver_row["awards"]


def test_notifications_delivery_privacy_and_read_status(client, pair, pool):
    from app.notifications import notify

    giver, receiver, outsider = pair

    def inbox(key):
        response = client.get("/api/notifications", headers=headers(key))
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == "no-store"
        return response.json()

    assert client.get("/api/notifications").status_code == 401
    assert inbox(receiver) == {"unread": 0, "items": []}
    note = dict(day=1, body="Private message")
    assert post(client, giver, "notes", **note).status_code == 204
    assert post(client, giver, "notes", **note).status_code == 409
    receiving_id = me(client, receiver)["me"]
    with pool.begin() as db:
        notify(db, giver["room_id"], receiving_id, "note_received", "1", at(2))
    notification, = inbox(receiver)["items"]
    assert set(notification) == {"id", "room_id", "kind", "created_at", "read_at", "timezone"}
    assert notification["kind"] == "note_received" and notification["read_at"] is None
    assert notification["room_id"] == receiver["room_id"]
    assert notification["created_at"].endswith("Z")
    assert not inbox(giver)["items"] and not inbox(outsider)["items"]

    path = f'notifications/{notification["id"]}/read'
    assert post(client, outsider, path).status_code == 404
    assert post(client, receiver, path).status_code == 204
    read_at = inbox(receiver)["items"][0]["read_at"]
    assert read_at and inbox(receiver)["unread"] == 0
    at(2, 1)
    assert post(client, receiver, path).status_code == 204
    assert inbox(receiver)["items"][0]["read_at"] == read_at

    rejected = offer(client, giver)
    assert decision(client, receiver, rejected, "reject").status_code == 204
    rated = offer(client, giver)
    submit(client, receiver, rated)
    assert rate_photo(client, giver, rated, 4).status_code == 204
    assert rate_photo(client, giver, rated, 4).status_code == 409
    unrated = offer(client, giver)
    submit(client, receiver, unrated)
    deadline = at(6, 17)
    run(pool, deadline)
    run(pool, deadline)

    assert sorted(item["kind"] for item in inbox(receiver)["items"]) == [
        "final_reveal", "mission_assigned", "mission_assigned", "mission_assigned",
        "mission_auto_rated", "mission_rated", "note_received",
    ]
    assert sorted(item["kind"] for item in inbox(giver)["items"]) == [
        "final_reveal", "mission_completed", "mission_completed", "mission_rejected",
    ]
    assert [item["kind"] for item in inbox(outsider)["items"]] == ["final_reveal"]
    assert post(client, receiver, "notifications/read-all").status_code == 204
    assert inbox(receiver)["unread"] == 0
    assert all(item["read_at"] for item in inbox(receiver)["items"])
    assert inbox(giver)["unread"] == 4


def test_mission_carries_through_midnight_with_independent_deadlines(client, pair, pool):
    giver, recipient, _ = pair
    at(2, 20)
    mid = offer(client, giver)
    assert play(client, recipient)["received"][0]["deadline"] == "2030-01-03T08:00:00Z"

    at(2, 21)
    view = play(client, giver)
    assert view["day"] == 2 and view["sent"][0]["status"] == "offered"
    assert view["next_attempt"] == 1
    assert post(client, giver, "notes", day=2, body="New day").status_code == 204
    assert post(client, giver, "missions", day=2, attempt=1, custom="New assignment").status_code == 204

    at(3, 7)
    submit(client, recipient, mid)
    assert next(m for m in play(client, giver)["sent"] if m["id"] == mid)["deadline"] == "2030-01-03T19:00:00Z"
    at(3, 18)
    assert next(m for m in play(client, giver)["sent"] if m["id"] == mid)["status"] == "submitted"
    deadline = at(3, 19)
    assert rate_photo(client, giver, mid, 5).status_code == 409
    run(pool, deadline)
    run(pool, deadline)
    assert play(client, giver)["next_attempt"] == 2
    assert next(m for m in play(client, recipient)["received"] if m["id"] == mid)["rating"] == 3
    with pool.connect() as db:
        assert db.scalars(select(score_events.c.amount).where(
            score_events.c.event == "missed_rating:" + mid)).all() == [-2]
        assert db.scalars(select(score_events.c.amount).where(
            score_events.c.event == "rate:" + mid)).all() == [3]

    # The photo was submitted on day 2. Its assignment day has already closed.
    assert play(client, giver)["gallery"] == []
    at(3, 21)
    assert play(client, giver)["gallery"][0]["day"] == 2


def test_completion_expires_at_exact_deadline(client, pair):
    giver, recipient, _ = pair
    at(2, 20)
    mid = offer(client, giver)
    at(3, 7)
    assert decision(client, recipient, mid, "accept").status_code == 204
    at(3, 8)
    response = client.post("/api/evidence/" + mid, headers=headers(recipient), content=jpeg())
    assert response.status_code == 409
    assert play(client, recipient)["received"][0]["status"] == "expired"
    assert play(client, giver)["next_attempt"] == 1


def test_final_cutoff_waives_short_evaluation_but_carryover_leaves_slots_open(client, pair, pool):
    from datetime import time
    from app.tables import rooms

    giver, recipient, _ = pair
    with pool.begin() as db:
        db.execute(rooms.update().where(rooms.c.id == giver["room_id"]).values(vote_time=time(6)))
    at(5, 20)
    mid = offer(client, giver)
    submit(client, recipient, mid)
    at(5, 21)
    assert play(client, giver)["day"] == 5 and play(client, giver)["next_attempt"] == 1
    assert play(client, giver)["sent"][0]["deadline"] == "2030-01-06T03:00:00Z"
    now = at(6, 3)
    run(pool, now)
    run(pool, now)
    assert play(client, recipient)["received"][0]["rating"] == 3
    assert play(client, giver)["day"] == 0
    with pool.connect() as db:
        giver_id = db.scalar(select(score_events.c.player_id).where(score_events.c.event == "assign:" + mid))
        assert not db.scalar(select(score_events.c.amount).where(
            score_events.c.event == "missed_rating:" + mid))
        assert db.scalar(select(score_events.c.amount).where(
            score_events.c.player_id == giver_id, score_events.c.day == 5,
            score_events.c.event == "missed_assignment")) == -3


def test_score_history_permissions_and_historical_adjustment_rank(client, pair, pool):
    from app.tables import rooms

    giver, recipient, host = pair
    g = me(client, giver)["me"]
    with pool.begin() as db:
        db.execute(rooms.update().where(rooms.c.id == giver["room_id"]).values(teasing=True))
        for event, amount in (("missed_rating:historical", -5), ("rate:historical", 4),
                              ("rating_adjustment:historical", 3)):
            db.execute(score_events.insert().values(
                room_id=giver["room_id"], player_id=g, day=1, event=event, amount=amount, created_at=at(2)))

    query = "/api/score-history"
    assert client.get(query).status_code == 401
    assert client.get(query + "?player_id=" + g, headers=headers(recipient)).status_code == 403
    assert client.get(query + "?player_id=" + "f" * 32, headers=headers(host)).status_code == 404
    own = client.get(query, headers=headers(giver)).json()
    audited = client.get(query + "?player_id=" + g, headers=headers(host)).json()
    assert own == audited
    assert (own["earned"], own["penalties"], own["score"]) == (7, -5, 2)
    assert {entry["action"] for entry in own["entries"]} == {"missed_rating", "rating", "rating_adjustment"}
    assert all(set(entry) == {"day", "created_at", "action", "amount"} for entry in own["entries"])

    at(6, 17)
    result = play(client, giver)["finale"]["standings"]
    assert (result[0]["player"], result[0]["score"], result[0]["rank"]) == (g, 12, 1)
    assert result[0]["awards"] == []
    assert result[0]["missed"] == 1
    assert client.get(query, headers=headers(giver)).json()["score"] == result[0]["score"]


def test_carried_rejection_counts_on_decision_day(client, pair, pool):
    giver, recipient, _ = pair
    at(2, 20)
    carried = offer(client, giver)
    at(2, 21)
    assert decision(client, recipient, carried, "reject").status_code == 204
    assert play(client, giver)["next_attempt"] == 1
    for _ in range(2):
        mid = offer(client, giver)
        assert decision(client, recipient, mid, "reject").status_code == 204
    view = play(client, giver)
    assert view["next_attempt"] is None and view["mission_limits"]["assigned"] == 0
    assert view["mission_limits"]["assignment_block"] == "missionRecipientRejectionLimit"
    at(3, 21)
    view = play(client, giver)
    assert view["next_attempt"] == 1 and view["mission_limits"]["assignment_block"] is None
    assert play(client, recipient)["mission_limits"]["rejections_left"] == 3
    with pool.connect() as db:
        rows = db.execute(select(score_events.c.day, score_events.c.amount).where(
            score_events.c.event.startswith("triple:"))).all()
    assert rows == [(2, -5), (2, -5)]


@pytest.mark.parametrize(("original", "second", "definitive"), [(2, 3, 3), (5, 2, 4), (3, 2, 3)])
def test_second_review_anonymity_rounding_and_score(client, pair, pool, monkeypatch, original, second, definitive):
    giver, recipient, reviewer = pair
    reviewer_id = me(client, reviewer)["me"]
    monkeypatch.setattr("app.review_routes.choice", lambda candidates: (
        reviewer_id if reviewer_id in candidates else pytest.fail("reviewer missing")))
    nickname = me(client, giver)["recipient"]["nickname"]
    mid = offer(client, giver, custom=f"{nickname}: Find a leaf")
    submit(client, recipient, mid)
    assert rate_photo(client, giver, mid, original).status_code == 204
    assert post(client, giver, "second-reviews/request", id=mid).status_code == 404
    assert mid in play(client, recipient)["review_requests"]
    assert post(client, recipient, "second-reviews/request", id=mid).status_code == 204
    assert post(client, recipient, "second-reviews/request", id=mid).status_code == 409
    assert play(client, recipient)["review_results"][mid]["status"] == "pending"
    review, = play(client, reviewer)["assigned_reviews"]
    assert set(review) == {"id", "prompt", "deadline"}
    assert mid not in str(review) and nickname not in str(review)
    assert review["prompt"] == {"custom": "•••: Find a leaf"}
    assert play(client, giver)["next_attempt"] == 2
    path = "/api/second-reviews/" + review["id"]
    assert client.get(path, headers=headers(reviewer)).status_code == 200
    assert client.get(path, headers=headers(giver)).status_code == 404
    assert client.get("/api/evidence/" + mid, headers=headers(reviewer)).status_code == 404
    assert post(client, recipient, "second-reviews/evaluate", id=review["id"], rating=second).status_code == 404

    before = play(client, reviewer)["score"]
    assert post(client, reviewer, "second-reviews/evaluate", id=review["id"], rating=second).status_code == 204
    assert post(client, reviewer, "second-reviews/evaluate", id=review["id"], rating=second).status_code == 404
    assert client.get(path, headers=headers(reviewer)).status_code == 404
    assert play(client, reviewer)["score"] == before
    recipient_play = play(client, recipient)
    assert recipient_play["received"][0]["rating"] == original
    assert recipient_play["review_results"][mid] == {
        "status": "completed", "rating": second, "definitive": definitive, "deadline": None,
    }
    audit = client.get("/api/score-history", headers=headers(recipient)).json()
    assert [r["amount"] for r in audit["entries"] if r["action"] == "second_review"] == (
        [definitive - original] if definitive != original else [])
    notifications = lambda key: client.get("/api/notifications", headers=headers(key)).json()["items"]
    assert sum(item["kind"] == "second_review_assigned" for item in notifications(reviewer)) == 1
    assert sum(item["kind"] == "second_review_resolved" for item in notifications(recipient)) == 1
    at(2, 21)
    assert play(client, reviewer)["gallery"] == play(client, recipient)["gallery"]
    assert len(play(client, reviewer)["gallery"]) == 1
    at(6, 17)
    standings = play(client, recipient)["finale"]["standings"]
    player_id = me(client, recipient)["me"]
    assert next(row for row in standings if row["player"] == player_id)["mean_rating"] == definitive


@pytest.mark.parametrize("reason", ["window", "final", "report", "withdraw"])
def test_second_review_invalidation(client, pair, pool, monkeypatch, reason):
    giver, recipient, reviewer = pair
    reviewer_id = me(client, reviewer)["me"]
    monkeypatch.setattr("app.review_routes.choice", lambda candidates: reviewer_id)
    if reason == "final":
        at(6, 14)
    mid = offer(client, giver)
    submit(client, recipient, mid)
    assert rate_photo(client, giver, mid, 4).status_code == 204
    assert post(client, recipient, "second-reviews/request", id=mid).status_code == 204
    review, = play(client, reviewer)["assigned_reviews"]
    if reason == "window":
        run(pool, at(2, 12))
    elif reason == "final":
        run(pool, at(6, 15))
    elif reason == "report":
        assert post(client, giver, "reports", kind="photo", ref=mid).status_code == 204
    else:
        assert post(client, recipient, "withdraw", id=mid).status_code == 204
    assert client.get("/api/second-reviews/" + review["id"], headers=headers(reviewer)).status_code == 404
    assert post(client, reviewer, "second-reviews/evaluate", id=review["id"], rating=5).status_code in (404, 409)
    assert play(client, recipient)["review_results"][mid] == {
        "status": "expired", "rating": None, "definitive": 4, "deadline": None,
    }
    with pool.connect() as db:
        assert not db.scalar(select(score_events.c.event).where(score_events.c.event.startswith("second_review:")))


def test_second_review_request_window_and_no_candidate(client, pair, monkeypatch):
    giver, recipient, reviewer = pair
    participants = {me(client, key)["me"] for key in (giver, recipient)}
    mid = offer(client, giver)
    submit(client, recipient, mid)
    assert rate_photo(client, giver, mid, 3).status_code == 204
    monkeypatch.setattr("app.scoring.active_ids", lambda *_: participants)
    assert post(client, recipient, "second-reviews/request", id=mid).json() == {"detail": "secondReviewNoReviewer"}
    at(2, 12)
    assert post(client, recipient, "second-reviews/request", id=mid).json() == {"detail": "secondReviewUnavailable"}
    assert not play(client, reviewer)["assigned_reviews"]


def test_game_incident_compensation_counts_only_as_points(client, pair, pool):
    player, _, _ = pair
    player_id = me(client, player)["me"]
    event = "day1_game_incident_compensation"
    with pool.begin() as db:
        db.execute(score_events.insert().values(
            room_id=player["room_id"], player_id=player_id, day=1, event=event, amount=4, created_at=at(2)))
    audit = client.get("/api/score-history", headers=headers(player)).json()
    assert audit["score"] == audit["earned"] == 4
    assert [(entry["action"], entry["amount"]) for entry in audit["entries"]] == [(event, 4)]
    at(6, 17)
    leader = play(client, player)["finale"]["standings"][0]
    assert (leader["player"], leader["rank"], leader["score"]) == (player_id, 1, 14)
    assert leader["completed"] == leader["notes"] == 0


def activate_compensation(pool, instant):
    from app.tables import compensation_config

    with pool.begin() as db:
        db.execute(compensation_config.update().values(activated_at=instant))


@pytest.mark.parametrize("valid,expected", [(0, 3), (1, 2), (2, 1), (3, 0)])
def test_compensation_daily_generation(client, pair, pool, valid, expected):
    giver, recipient, _ = pair
    activate_compensation(pool, at(1))
    at(2)
    safety = offer(client, giver)
    assert decision(client, recipient, safety, "protect").status_code == 204
    for _ in range(valid):
        ordinary = offer(client, giver)
        assert decision(client, recipient, ordinary, "reject").status_code == 204
    assert play(client, recipient)["compensation"] == []
    boundary = at(2, 21)
    run(pool, boundary)
    run(pool, boundary)
    view = play(client, recipient)
    assert len(view["compensation"]) == expected
    assert all(m["day"] == 2 and m["status"] == "offered" for m in view["compensation"])
    audit = client.get("/api/score-history", headers=headers(recipient)).json()
    assert not any(event["action"] == "no_mission" for event in audit["entries"])


def test_compensation_rollout_and_carried_offer_counted_once(client, pair, pool):
    giver, recipient, _ = pair
    activate_compensation(pool, at(2, 6))  # Day 1 already in progress.
    at(2, 20)
    offer(client, giver)
    at(2, 21)
    assert not play(client, recipient)["compensation"]
    at(3, 21)
    assert [m["day"] for m in play(client, recipient)["compensation"]] == [3, 3, 3]
    at(4, 21)
    missions = play(client, recipient)["compensation"]
    assert len([m for m in missions if m["day"] == 3 and m["status"] == "expired"]) == 3
    assert len([m for m in missions if m["day"] == 4 and m["status"] == "offered"]) == 3
    audit = client.get("/api/score-history", headers=headers(giver)).json()
    assert any(event["action"] == "no_mission" and event["day"] == 1 and event["amount"] == 5
               for event in audit["entries"])
    assert any(event["action"] == "missed_assignment" and event["day"] == 2 and event["amount"] == -3
               for event in audit["entries"])


def test_room_compensation_backfill_is_scoped_idempotent_and_preserves_history(client, pair, pool, monkeypatch):
    from uuid import uuid4
    from app import backfill_8xe4t7_compensation as repair
    from app.tables import (assignments, compensation_batches, compensation_config, compensation_missions,
                            missions, notifications, rooms)

    giver, recipient, host = pair
    room_id = giver["room_id"]
    giver_id, recipient_id, host_id = (me(client, member)["me"] for member in pair)
    with pool.begin() as db:
        room = db.execute(select(rooms).where(rooms.c.id == room_id)).one()
        monkeypatch.setattr(repair, "ROOM_ID", room_id)
        monkeypatch.setattr(repair, "ROOM_CODE", room.code)
        monkeypatch.setattr(repair, "ROOM_START", room.start_date)
        db.execute(compensation_config.update().values(activated_at=at(3, 20)))
        db.execute(settlements.insert().values(room_id=room_id, day=2, settled_at=at(3, 21)))
        db.execute(assignments.update().where(assignments.c.room_id == room_id,
                   assignments.c.recipient == host_id).values(suspended=True))
        for day, attempt, status in [(1, 1, "expired"), (2, 1, "protected"), (2, 2, "rejected"), (2, 3, "expired")]:
            db.execute(missions.insert().values(id=uuid4().hex, room_id=room_id, giver=giver_id, day=day,
                attempt=attempt, status=status, prompt={"custom": "Fixture mission"}, created_at=at(3)))
        db.execute(score_events.insert().values(room_id=room_id, player_id=giver_id, day=2,
                   event="missed_assignment", amount=-3, created_at=at(3, 21)))
        original = {table: db.execute(select(table)).all()
                    for table in (score_events, missions, settlements, compensation_config)}

    now = at(4, 12)
    with pool.begin() as db:
        preview = repair.backfill(db, "preview", now=now)
        assert preview["can_apply"] and preview["expected_total"] == 7 and preview["recorded_total"] == 0
        with pytest.raises(ValueError, match="Day 3 is not open"):
            repair.backfill(db, "apply", now=at(4, 21))
        assert db.scalar(select(compensation_batches.c.room_id)) is None
        db.execute(score_events.insert().values(room_id=room_id, player_id=giver_id, day=2,
                   event="no_mission", amount=5, created_at=now))
        with pytest.raises(ValueError, match="legacy no-mission"):
            repair.backfill(db, "apply", now=now)
        db.execute(score_events.delete().where(score_events.c.event == "no_mission"))

    generate = repair.compensation.generate

    def interrupted(*args):
        generate(*args)
        raise RuntimeError("Interrupted after generation")

    with monkeypatch.context() as patch:
        patch.setattr(repair.compensation, "generate", interrupted)
        with pytest.raises(RuntimeError, match="Interrupted"):
            with pool.begin() as db:
                repair.backfill(db, "apply", now=now)
    with pool.begin() as db:
        assert db.scalar(select(compensation_batches.c.room_id)) is None
        assert db.scalar(select(notifications.c.id)) is None
        applied = repair.backfill(db, "apply", now=now)
        assert applied["outcome"] == "created" and applied["statuses"] == {"offered": 7}
        rows = db.execute(select(compensation_missions)).all()
        assert {(row.room_id, row.source_day, row.day) for row in rows} == {(room_id, 2, 3)}
        assert sum(row.player_id == recipient_id for row in rows) == 1
        assert host_id not in {row.player_id for row in rows}
        notices = db.execute(select(notifications)).all()
        assert {(row.room_id, row.kind, row.event_key) for row in notices} == {(room_id, "compensation_available", "2")}
        assert len(notices) == 3

    with pool.begin() as db:
        assert repair.backfill(db, "apply", now=now)["outcome"] == "already_recorded"
        assert repair.backfill(db, "verify", now=now)["verified"]
        assert db.execute(select(compensation_missions)).all() == rows
        assert db.execute(select(notifications)).all() == notices
        assert all(db.execute(select(table)).all() == snapshot for table, snapshot in original.items())


def upload_compensation(client, key, mission_id):
    return client.post("/api/compensation-evidence/" + mission_id, headers=headers(key), content=jpeg())


def test_compensation_evidence_replacement_invalidates_stale_review(client, pair, pool, monkeypatch):
    _, recipient, reviewer = pair
    activate_compensation(pool, at(1))
    at(2, 21)
    mission, *_ = play(client, recipient)["compensation"]
    reviewer_id = me(client, reviewer)["me"]
    monkeypatch.setattr("app.compensation_routes.choice", lambda _: reviewer_id)
    assert upload_compensation(client, recipient, mission["id"]).status_code == 204
    old, = play(client, reviewer)["compensation_reviews"]
    own = next(m for m in play(client, recipient)["compensation"] if m["id"] == mission["id"])
    assert own["replace_until"] == "2030-01-03T21:00:00Z"
    path = "/api/compensation-evidence/"
    old_photo = client.get(path + old["id"], headers=headers(reviewer)).content
    replace = path + mission["id"] + "/replace"
    assert client.post(replace, headers=headers(reviewer), content=jpeg("red")).status_code == 404
    assert client.post(replace, headers=headers(recipient), content=b"invalid").status_code == 422
    assert client.get(path + old["id"], headers=headers(reviewer)).content == old_photo
    assert client.post(replace, headers=headers(recipient), content=jpeg("red")).status_code == 204
    new, = play(client, reviewer)["compensation_reviews"]
    assert new["id"] != old["id"] and new["deadline"] == old["deadline"]
    assert client.get(path + old["id"], headers=headers(reviewer)).status_code == 404
    assert client.get(path + new["id"], headers=headers(reviewer)).content != old_photo
    assert post(client, reviewer, "compensation-evaluate", id=old["id"], rating=5).status_code == 404
    assert post(client, reviewer, "compensation-evaluate", id=new["id"], rating=3).status_code == 204
    assert client.post(replace, headers=headers(recipient), content=jpeg("blue")).status_code == 404


def test_compensation_private_evaluation_and_awards(client, pair, pool, monkeypatch):
    giver, recipient, reviewer = pair
    activate_compensation(pool, at(1))
    at(2, 21)
    mission, *_ = play(client, recipient)["compensation"]
    reviewer_id = me(client, reviewer)["me"]
    monkeypatch.setattr("app.compensation_routes.choice", lambda candidates: (
        reviewer_id if reviewer_id in candidates else pytest.fail("reviewer missing")))
    assert upload_compensation(client, giver, mission["id"]).status_code == 404
    assert upload_compensation(client, recipient, mission["id"]).status_code == 204
    assert upload_compensation(client, recipient, mission["id"]).status_code == 404
    assert play(client, recipient)["next_attempt"] == 1
    review, = play(client, reviewer)["compensation_reviews"]
    assert set(review) == {"id", "deadline", "prompt"} and review["id"] != mission["id"]
    before = play(client, reviewer)["score"]
    photo = "/api/compensation-evidence/" + review["id"]
    assert client.get(photo, headers=headers(giver)).status_code == 404
    assert client.get(photo, headers=headers(reviewer)).status_code == 200
    assert b"Exif" not in client.get(photo, headers=headers(reviewer)).content
    assert post(client, recipient, "compensation-evaluate", id=review["id"], rating=5).status_code == 404
    assert post(client, reviewer, "compensation-evaluate", id=review["id"], rating=5).status_code == 204
    assert post(client, reviewer, "compensation-evaluate", id=review["id"], rating=5).status_code == 404
    assert client.get(photo, headers=headers(reviewer)).status_code == 404
    assert play(client, reviewer)["score"] == before
    audit = client.get("/api/score-history", headers=headers(recipient)).json()
    assert [r["amount"] for r in audit["entries"] if r["action"] == "compensation_rate"] == [5]
    at(6, 17)
    row = next(p for p in play(client, recipient)["finale"]["standings"] if p["player"] == me(client, recipient)["me"])
    assert row["completed"] == 1 and row["mean_rating"] == 5
    assert row["assigned"] == row["declined"] == row["committed_days"] == 0
    assert not {"brave", "generous", "custom_creative"} & set(row["awards"])


@pytest.mark.parametrize("no_reviewer", [False, True])
def test_compensation_auto_evaluation_deadline(client, pair, pool, monkeypatch, no_reviewer):
    _, recipient, _ = pair
    activate_compensation(pool, at(1))
    at(2, 21)
    mission, *_ = play(client, recipient)["compensation"]
    if no_reviewer:
        player_id = me(client, recipient)["me"]
        monkeypatch.setattr("app.scoring.active_ids", lambda *_: {player_id})
    assert upload_compensation(client, recipient, mission["id"]).status_code == 204
    if not no_reviewer:
        at(3, 8)
        assert next(m for m in play(client, recipient)["compensation"] if m["id"] == mission["id"])["status"] == "submitted"
    boundary = at(3, 9)
    run(pool, boundary)
    run(pool, boundary)
    audit = client.get("/api/score-history", headers=headers(recipient)).json()
    assert [r["amount"] for r in audit["entries"] if r["action"] == "compensation_auto"] == [3]


def test_compensation_final_batch_and_settlement(client, pair, pool):
    giver, recipient, _ = pair
    activate_compensation(pool, at(1))
    at(6, 8)
    mission = offer(client, giver)
    assert decision(client, recipient, mission, "reject").status_code == 204
    view = play(client, recipient)
    previous = [m for m in view["compensation"] if m["day"] == 5]
    assert len(previous) == 3 and view["compensation_checkpoint"] == "2030-01-06T09:00:00Z"
    at(6, 9)
    final_batch = [m for m in play(client, recipient)["compensation"] if m["day"] == 5]
    assert len(final_batch) == 5
    assert {m["id"] for m in previous} <= {m["id"] for m in final_batch}
    view = play(client, giver)
    assert view["mission_limits"]["assigned"] == 0 and view["next_attempt"] == 2
    offer(client, giver)
    view = play(client, giver)
    assert view["mission_limits"]["assigned"] == 1 and view["next_attempt"] == 3
    assert view["mission_limits"]["assignment_block"] is None
    at(6, 14)
    assert upload_compensation(client, recipient, final_batch[-1]["id"]).status_code == 204
    offer(client, giver)
    assert play(client, giver)["mission_limits"]["assigned"] == 2
    final = at(6, 17)
    run(pool, final)
    run(pool, final)
    view = play(client, recipient)
    assert [m["rating"] for m in view["compensation"] if m["rating"] is not None] == [3]
    assert sum(m["status"] == "expired" for m in view["compensation"] if m["day"] == 5) == 4
    audit = client.get("/api/score-history", headers=headers(recipient)).json()
    assert [r["amount"] for r in audit["entries"] if r["action"] == "compensation_auto"] == [3]
    row = next(p for p in view["finale"]["standings"] if p["player"] == me(client, recipient)["me"])
    assert row["score"] == audit["score"] and row["completed"] == 1


@pytest.mark.parametrize("pending_count", [1, 2, 3])
def test_final_compensation_leaves_all_ordinary_slots_open(client, pair, pool, pending_count):
    giver, recipient, _ = pair
    activate_compensation(pool, at(1))
    at(5, 8)
    for _ in range(3):
        offer(client, giver)
    at(6, 8)
    # Rejections count toward the shortfall calculation but free ordinary slots.
    previous_attempts = 3 - pending_count
    for _ in range(previous_attempts):
        assert decision(client, recipient, offer(client, giver), "reject").status_code == 204

    at(6, 9)

    def pending_compensation():
        return [item for item in play(client, recipient)["compensation"]
                if item["day"] == 5 and item["status"] == "offered"]

    batch = pending_compensation()
    assert len(batch) == pending_count
    assigned = []
    for used in range(3):
        view = play(client, giver)
        assert view["mission_limits"]["assigned"] == used
        assert view["mission_limits"]["assignments"] == 3
        assert view["mission_limits"]["assignment_block"] is None
        assert view["next_attempt"] == previous_attempts + used + 1
        assigned.append(offer(client, giver))

    view = play(client, giver)
    assert view["mission_limits"]["assigned"] == 3
    assert view["next_attempt"] is None
    assert view["mission_limits"]["assignment_block"] == "missionAssignmentLimit"
    response = post(client, giver, "missions", day=5, attempt=previous_attempts + 4, custom="Over quota")
    assert response.status_code == 409 and response.json()["detail"] == "missionAssignmentLimit"
    assert pending_compensation() == batch

    if previous_attempts == 2:
        assert decision(client, recipient, assigned[0], "reject").status_code == 204
        view = play(client, giver)
        assert view["mission_limits"]["assigned"] == 2
        assert view["next_attempt"] is None
        assert view["mission_limits"]["assignment_block"] == "missionRecipientRejectionLimit"


def test_compensation_report_blocks_photo_and_removes_unrated_reward(client, pair, pool, monkeypatch):
    giver, recipient, reviewer = pair
    activate_compensation(pool, at(1))
    at(2, 21)
    mission, *_ = play(client, recipient)["compensation"]
    reviewer_id = me(client, reviewer)["me"]
    monkeypatch.setattr("app.compensation_routes.choice", lambda _: reviewer_id)
    at(3, 20)
    assert upload_compensation(client, recipient, mission["id"]).status_code == 204
    review, = play(client, reviewer)["compensation_reviews"]
    assert client.get("/api/gallery", headers=headers(giver)).json() == []
    at(3, 21)
    photo, = client.get("/api/gallery", headers=headers(giver)).json()
    assert photo["day"] == 2 and photo["id"] not in (mission["id"], review["id"])
    path = "/api/gallery/" + photo["id"]
    for member in (giver, recipient, reviewer):
        assert client.get("/api/gallery", headers=headers(member)).json() == [photo]
        assert client.get(path, headers=headers(member)).status_code == 200
        thumb = client.get(path + "/thumbnail", headers=headers(member))
        assert thumb.status_code == 200 and Image.open(BytesIO(thumb.content)).width == 400
    assert client.get("/api/compensation-evidence/" + review["id"], headers=headers(giver)).status_code == 404
    assert post(client, giver, "reports", kind="photo", ref=photo["id"]).status_code == 204
    assert client.get(path, headers=headers(reviewer)).status_code == 404
    assert client.get(path + "/thumbnail", headers=headers(reviewer)).status_code == 404
    assert client.get("/api/gallery", headers=headers(recipient)).json() == []
    assert client.get("/api/compensation-evidence/" + review["id"], headers=headers(reviewer)).status_code == 404
    assert post(client, reviewer, "compensation-evaluate", id=review["id"], rating=5).status_code == 404
    assert post(client, recipient, "withdraw", id=mission["id"]).status_code == 204
    from app.tables import compensation_missions

    with pool.connect() as db:
        retained = db.execute(select(compensation_missions.c.jpeg, compensation_missions.c.thumbnail).where(
            compensation_missions.c.id == mission["id"])).one()
        assert retained == (None, None)
    run(pool, at(6, 17))
    audit = client.get("/api/score-history", headers=headers(recipient)).json()
    assert all(not event["action"].startswith("compensation_") for event in audit["entries"])
    assert client.get("/api/compensation-evidence/" + mission["id"], headers=headers(giver)).status_code == 404


def test_compensation_final_short_day_keeps_existing_score_waiver(client, pair, pool):
    from datetime import time
    from app.tables import rooms

    giver, recipient, _ = pair
    activate_compensation(pool, at(1))
    with pool.begin() as db:
        db.execute(rooms.update().where(rooms.c.id == giver["room_id"]).values(vote_time=time(5)))
    at(5, 21)
    view = play(client, recipient)
    assert len([m for m in view["compensation"] if m["day"] == 5]) == 6
    assert play(client, giver)["next_attempt"] == 1
    run(pool, at(6, 2))
    audit = client.get("/api/score-history", headers=headers(giver)).json()
    assert not any(r["day"] == 5 and r["action"] == "missed_assignment" for r in audit["entries"])


def test_gallery_publishes_all_27_closed_day_photos_to_all_members(client, pool, monkeypatch):
    from uuid import uuid4
    from app.tables import assignments, evidence, missions, second_reviews

    monkeypatch.setitem(SETTINGS, "capacity", 9)
    keys, _ = lobby(client, 9)
    appoint(client, keys)
    assert post(client, keys[0], "draw").status_code == 204
    ids = [me(client, key)["me"] for key in keys]
    room_id = keys[0]["room_id"]

    def instant(hour, date=3):
        return datetime(2030, 1, date, hour, tzinfo=timezone.utc)

    expected = set()
    submitted = []
    review_id = uuid4().hex
    next_day_photo = uuid4().hex
    with pool.begin() as db:
        pairs = db.execute(select(assignments).where(assignments.c.room_id == room_id)).all()
        for index, assignment in enumerate(pairs):
            for attempt in range(1, 4):
                mid, photo_id = uuid4().hex, uuid4().hex
                awaiting = attempt == 3 and index in (0, 1, 2)
                carried = index == 0 and attempt == 1
                db.execute(missions.insert().values(
                    id=mid, room_id=room_id, giver=assignment.giver, day=1 if carried else 2, attempt=attempt,
                    prompt={"custom": "Private mission"}, status="submitted" if awaiting else "rated",
                    rating=None if awaiting else 4, created_at=instant(20, date=2) if carried else instant(15),
                    submitted_at=instant(20 if awaiting else 7 if carried else 16),
                    rated_at=None if awaiting else instant(17), resolved_at=None if awaiting else instant(17)))
                db.execute(evidence.insert().values(mission_id=mid, photo_id=photo_id, jpeg=jpeg()))
                expected.add(photo_id)
                if carried:
                    reviewer = next(player for player in ids if player not in (assignment.giver, assignment.recipient))
                    db.execute(second_reviews.insert().values(id=review_id, room_id=room_id,
                        mission_id=mid, reviewer=reviewer, deadline=instant(5, date=4), status="pending"))
                if awaiting:
                    submitted.append((mid, photo_id, keys[ids.index(assignment.giver)]))
        mid = uuid4().hex
        db.execute(missions.insert().values(id=mid, room_id=room_id, giver=pairs[-1].giver,
            day=2, attempt=4, prompt={"custom": "Private mission"}, status="rated", rating=4,
            created_at=instant(20), submitted_at=instant(21), rated_at=instant(22), resolved_at=instant(22)))
        db.execute(evidence.insert().values(mission_id=mid, photo_id=next_day_photo, jpeg=jpeg()))

    def gallery(key):
        response = client.get("/api/gallery", headers=headers(key))
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        photos = response.json()
        assert all(set(row) == {"id", "day", "nickname", "avatar"} for row in photos)
        return photos

    at(3, 20)
    assert gallery(keys[0]) == []
    at(3, 21)
    initial = gallery(keys[0])
    assert len(initial) == 27 and {photo["id"] for photo in initial} == expected
    assert {photo["day"] for photo in initial} == {2}
    assert all(gallery(key) == initial for key in keys)
    for key in keys[:3]:
        assert gallery(key) == play(client, key)["gallery"]
        for row in initial:
            response = client.get("/api/gallery/" + row["id"], headers=headers(key))
            assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    path = "/api/gallery/" + initial[0]["id"]
    assert client.get(path, headers={"X-Room-Id": room_id}).status_code == 401
    assert client.get(path, headers=headers(keys[0]) | {"X-Room-Id": uuid4().hex}).status_code == 403
    assert client.get("/api/gallery/" + review_id, headers=headers(keys[0])).status_code == 404

    at(4, 6)
    mid, _, giver = submitted[0]
    assert rate_photo(client, giver, mid, 5).status_code == 204
    assert gallery(keys[0]) == initial
    run(pool, at(4, 8))
    assert gallery(keys[0]) == initial
    at(4, 21)
    assert gallery(keys[0])[:27] == initial
    assert [(photo["day"], photo["id"]) for photo in gallery(keys[0])[27:]] == [(3, next_day_photo)]


def test_gallery_accepts_legacy_rating_without_timestamp(client, pair, pool):
    from app.tables import missions

    giver, recipient, viewer = pair
    at(2, 20)
    mid = offer(client, giver)
    submit(client, recipient, mid)
    assert rate_photo(client, giver, mid, 4).status_code == 204
    with pool.begin() as db:
        db.execute(missions.update().where(missions.c.id == mid).values(rated_at=None))
    at(2, 21)
    response = client.get("/api/gallery", headers=headers(viewer))
    assert response.status_code == 200 and len(response.json()) == 1
    assert client.get("/api/gallery/" + response.json()[0]["id"], headers=headers(viewer)).status_code == 200


def test_gallery_reactions_and_comments_keep_authors_private(client, pair, pool):
    from app.tables import evidence, gallery_comments, gallery_reactions

    giver, uploader, viewer = pair
    mid = offer(client, giver)
    submit(client, uploader, mid)
    with pool.connect() as db:
        pid = db.scalar(select(evidence.c.photo_id).where(evidence.c.mission_id == mid))
    assert post(client, viewer, "gallery/react", id=pid, reaction="heart").status_code == 404
    assert post(client, viewer, "gallery/comment", id=pid, body="Too early").status_code == 404
    at(2, 21)
    scores = [play(client, key)["score"] for key in pair]
    created = post(client, viewer, "rooms", **profile(1), settings=SETTINGS | {"start_date": "2030-01-04"})
    assert created.status_code == 201
    other = created.json()
    assert post(client, viewer | other, "gallery/react", id=pid, reaction="heart").status_code == 404
    assert post(client, viewer | other, "gallery/comment", id=pid, body="Wrong room").status_code == 404
    assert client.get("/api/gallery/feed", headers=headers(viewer | other)).json() == []
    assert client.get("/api/gallery/feed", headers={"X-Room-Id": viewer["room_id"]}).status_code == 401
    assert post(client, viewer, "gallery/react", id=pid, reaction="unsupported").status_code == 422
    assert post(client, viewer, "gallery/comment", id=pid, body="x" * 301).status_code == 422
    assert post(client, viewer, "gallery/comment", id=pid, body="  ").status_code == 422
    for participant in (viewer, uploader):
        assert post(client, participant, "gallery/react", id=pid, reaction="heart").status_code == 200
    assert post(client, uploader, "gallery/react", id=pid, reaction="laugh").json()["counts"] == {"heart": 1, "laugh": 1}
    assert post(client, uploader, "gallery/react", id=pid, reaction="laugh").json()["counts"] == {"heart": 1, "laugh": 1}
    assert post(client, viewer, "gallery/react", id=pid, reaction=None).json()["counts"] == {"laugh": 1}

    original, = post(client, viewer, "gallery/comment", id=pid, body="First comment").json()["comments"]
    assert original["own"] is True
    assert post(client, giver, "gallery/delete-comment", id=original["id"]).status_code == 404
    assert post(client, viewer, "gallery/delete-comment", id=original["id"]).json()["comments"] == []
    posted, = post(client, uploader, "gallery/comment", id=pid, body="👍" * 300).json()["comments"]
    entry, = client.get("/api/gallery/feed", headers=headers(viewer)).json()
    assert set(entry) == {"id", "day", "nickname", "avatar", "counts", "reaction", "comments", "image_version"}
    assert entry["counts"] == {"laugh": 1} and entry["reaction"] is None
    assert entry["comments"] == [posted | {"own": False}]
    author = me(client, uploader)["me"]
    with pool.connect() as db:
        assert db.scalar(select(gallery_comments.c.author_id)) == author
    assert [play(client, key)["score"] for key in pair] == scores

    assert post(client, uploader, "withdraw", id=mid).status_code == 204
    assert client.get("/api/gallery/feed", headers=headers(viewer)).json() == []
    with pool.connect() as db:
        assert db.scalar(select(gallery_reactions.c.photo_id)) is None
        assert db.scalar(select(gallery_comments.c.photo_id)) is None


def test_gallery_comment_reports_use_existing_conflict_checks(client, pair):
    giver, uploader, host = pair
    mid = offer(client, giver)
    submit(client, uploader, mid)
    at(2, 21)
    pid = play(client, host)["gallery"][0]["id"]
    body = post(client, uploader, "gallery/comment", id=pid, body="Reported comment").json()
    comment, = body["comments"]
    assert post(client, giver, "reports", kind="comment", ref=comment["id"], reason="abuse").status_code == 204
    entry, = client.get("/api/gallery/feed", headers=headers(uploader)).json()
    assert entry["comments"] == []
    assert client.get("/api/gallery/" + pid, headers=headers(giver)).status_code == 200
    case, = play(client, host)["cases"]
    assert case["kind"] == "comment" and case["content"] == {"custom": "Reported comment"}
    assert post(client, giver, "resolve", id=case["id"], action="remove").status_code == 403
    assert post(client, host, "resolve", id=case["id"], action="expel", confirmed=True).status_code == 422
    assert post(client, host, "resolve", id=case["id"], action="dismiss").status_code == 204
    assert client.get("/api/gallery/feed", headers=headers(giver)).json()[0]["comments"] == [comment | {"own": False}]
    assert post(client, giver, "reports", kind="comment", ref=comment["id"], reason="abuse").status_code == 409
    assert post(client, host, "reports", kind="comment", ref=comment["id"], reason="abuse").status_code == 204
    assert play(client, host)["cases"] == []
    second, = post(client, uploader, "gallery/comment", id=pid, body="Another comment").json()["comments"]
    assert post(client, giver, "reports", kind="comment", ref=second["id"], reason="abuse").status_code == 204
    second_case, = play(client, host)["cases"]
    assert post(client, host, "resolve", id=second_case["id"], action="remove").status_code == 204
    assert post(client, uploader, "gallery/delete-comment", id=second["id"]).status_code == 404

    # Photo reports block all writes on the photo and hide its interactions.
    assert post(client, giver, "reports", kind="photo", ref=pid).status_code == 204
    assert post(client, host, "gallery/comment", id=pid, body="Blocked").status_code == 404
    assert post(client, host, "gallery/react", id=pid, reaction="angry").status_code == 404
    assert client.get("/api/gallery/feed", headers=headers(uploader)).json() == []


def test_finale_schedule_separates_voting_from_activity_and_reveal(client, pair):
    giver, receiver, host = pair
    g, r = [me(client, k)["me"] for k in (giver, receiver)]
    schedule = {"vote_close_time": "17:00", "reveal_time": "21:00"}
    assert post(client, giver, "finale-schedule", **schedule).status_code == 403
    assert post(client, host, "finale-schedule", vote_close_time="17:00", reveal_time="17:00").status_code == 422
    assert post(client, host, "finale-schedule", vote_close_time="17:00", reveal_time="18:00").status_code == 422
    assert post(client, host, "finale-schedule", **schedule).status_code == 204
    assert me(client, host)["settings"]["vote_time"] == "18:00:00"

    at(5, 20)
    assert post(client, receiver, "vote", guess=g).status_code == 409
    at(5, 21)
    assert post(client, receiver, "vote", guess=None, favorite=g).status_code == 204
    assert post(client, receiver, "vote", guess=g, favorite=None).status_code == 204
    assert play(client, receiver)["finale"]["ballot"] == {"guess": g, "favorite": None}
    assert play(client, giver)["finale"]["ballot"] is None

    at(6, 14)
    assert post(client, receiver, "vote", guess=None).status_code == 409
    assert post(client, host, "finale-schedule", vote_close_time="19:00", reveal_time="22:00").status_code == 409
    assert post(client, host, "finale-schedule", reveal_time="22:00").status_code == 204
    assert play(client, receiver)["day"] == 5
    at(6, 18)
    before_score = play(client, receiver)["score"]
    before = play(client, receiver)["finale"]
    assert not before["voting"] and before["ballot"]["guess"] == g and before["standings"] is None
    at(6, 19)
    result = play(client, receiver)["finale"]
    player = next(row for row in result["standings"] if row["player"] == r)
    assert result["ballot"] is None and player["score"] == before_score + 10
    assert play(client, receiver)["finale"]["standings"] == result["standings"]
    assert post(client, host, "finale-schedule", reveal_time="23:00").status_code == 409


def test_finale_notes_remain_private_unscored_and_moderatable(client, pair, pool):
    from app.tables import final_notes, notifications
    giver, receiver, host = pair
    g, r, h = [me(client, key)["me"] for key in pair]
    outsider = register(client)

    def inbox(key, query=""):
        return client.get("/api/final-notes" + query, headers=headers(key)).json()

    def sent(key):
        return client.get("/api/final-notes/sent", headers=headers(key))

    assert sent(outsider | {"room_id": giver["room_id"]}).status_code == 403
    at(5, 20)
    assert post(client, giver, "final-notes", recipient=r, body="Too soon").status_code == 409
    at(5, 21)
    assert post(client, giver, "final-notes", recipient=g, body="Self").status_code == 422
    assert post(client, giver, "final-notes", recipient="a" * 32, body="Other room").status_code == 422
    assert client.get("/api/final-notes", headers=headers(outsider | {"room_id": giver["room_id"]})).status_code == 403

    assert post(client, giver, "final-notes", recipient=r, body="Invalid gift", sweet="unknown_gift").status_code == 422

    scores = [play(client, key)["score"] for key in pair]
    for slot in range(50):
        target = h if slot == 25 else r
        gift = {} if target == h else {"sweet": "heartHands"}
        assert post(client, giver, "final-notes", recipient=target, body=f"Special {slot}", **gift).status_code == 204
    assert post(client, giver, "final-notes", recipient=h, body="Over quota").status_code == 409
    assert play(client, giver)["finale"]["notes_sent"] == 50
    assert [play(client, key)["score"] for key in pair] == scores
    assert not play(client, giver)["sent_note"] and not play(client, receiver)["received_notes"]

    first = inbox(receiver)
    assert len(first["notes"]) == 14 and first["has_more"]
    assert len(inbox(receiver, "?offset=42")["notes"]) == 7
    assert inbox(giver) == {"notes": [], "has_more": False}
    legacy_note, = inbox(host)["notes"]
    assert legacy_note["sweet"] is None
    note = first["notes"][0]
    assert set(note) == {"id", "body", "sweet"} and note["sweet"] == "heartHands"
    assert note in sent(giver).json() and legacy_note in sent(giver).json()
    assert len(sent(giver).json()) == 50 and sent(receiver).json() == [] and sent(host).json() == []
    assert post(client, host, "reports", kind="final_note", ref=note["id"]).status_code == 404
    assert post(client, receiver, "reports", kind="final_note", ref=note["id"]).status_code == 204
    assert note not in inbox(receiver)["notes"] and note not in sent(giver).json()
    case, = play(client, host)["cases"]
    assert case["kind"] == "final_note" and case["content"] == {"custom": note["body"]}
    assert post(client, host, "resolve", id=case["id"], action="dismiss").status_code == 204
    assert note in inbox(receiver)["notes"] and note in sent(giver).json()
    with pool.connect() as db:
        assert db.scalar(select(func.count()).select_from(final_notes)) == 50
        assert db.scalar(select(func.count()).select_from(notifications)
                         .where(notifications.c.kind == "final_note_received")) == 50

    at(6, 18)  # After reveal, before midnight
    assert play(client, receiver)["finale"]["standings"]
    assert inbox(receiver)["notes"][0] == note and note in sent(giver).json()
    assert post(client, receiver, "final-notes", recipient=h, body="Still today").status_code == 204
    at(6, 21)
    assert not play(client, receiver)["finale"]["can_send_notes"]
    assert post(client, receiver, "final-notes", recipient=h, body="Too late").status_code == 409


@pytest.mark.skipif(not POSTGRES, reason="requires PostgreSQL row locks")
def test_concurrent_last_finale_note_accepts_one_send(client, pair, pool):
    from uuid import uuid4
    from app.tables import final_notes, notifications
    giver, receiver, host = pair
    g, r, h = [me(client, key)["me"] for key in pair]
    now = at(6)
    with pool.begin() as db:
        db.execute(final_notes.insert(), [dict(id=uuid4().hex, room_id=giver["room_id"],
            sender=g, recipient=r, slot=slot, body="Existing note", created_at=now) for slot in range(1, 50)])
    barrier = Barrier(2)

    def send(target):
        barrier.wait(timeout=5)
        return post(client, giver, "final-notes", recipient=target, body="Last slot").status_code

    with ThreadPoolExecutor(2) as workers:
        assert sorted(workers.map(send, [r, h])) == [204, 409]
    with pool.connect() as db:
        assert db.scalar(select(func.count()).select_from(final_notes)) == 50
        assert db.scalar(select(func.count()).select_from(notifications)
                         .where(notifications.c.kind == "final_note_received")) == 1


def test_combined_jar_pages_keep_both_note_types_and_hide_reports(client, pair):
    giver, receiver, host = pair
    recipient = me(client, receiver)["me"]
    outsider = register(client)

    def jar(key, page=1):
        return client.get("/api/received-notes", params={"page": page}, headers=headers(key))

    def gifts(key):
        return client.get("/api/received-notes/gifts", headers=headers(key))

    assert post(client, giver, "notes", day=1, body="First day", sweet="cake").status_code == 204
    at(5, 21)
    assert post(client, giver, "notes", day=5, body="Last day", sweet="tea").status_code == 204
    for i in range(27):
        assert post(client, giver, "final-notes", recipient=recipient, body=f"Finale {i}",
                    sweet="heartHands" if i % 2 else None).status_code == 204

    pages = [jar(receiver, n).json() for n in (1, 2, 3)]
    assert [len(page["notes"]) for page in pages] == [14, 14, 1]
    assert [(page["page"], page["pages"], page["count"]) for page in pages] == [(n, 3, 29) for n in (1, 2, 3)]
    notes = [note for page in pages for note in page["notes"]]
    assert [note["body"] for note in notes[-2:]] == ["Last day", "First day"]
    assert [note["sweet"] for note in notes[-2:]] == ["tea", "cake"]
    finale = {note["body"]: note for note in notes[:-2]}
    assert len(finale) == 27
    for i in range(27):
        note = finale[f"Finale {i}"]
        assert set(note) == {"final_id", "body", "sweet", "day"}
        assert note["final_id"] and note["day"] == 5 and note["sweet"] == ("heartHands" if i % 2 else None)
    assert gifts(receiver).json() == [{key: value for key, value in note.items() if key != "body"} for note in notes]
    assert gifts(host).json() == []
    assert gifts(outsider | {"room_id": giver["room_id"]}).status_code == 403
    assert not jar(host).json()["notes"]
    assert jar(outsider | {"room_id": giver["room_id"]}).status_code == 403

    assert post(client, receiver, "reports", kind="final_note", ref=finale["Finale 0"]["final_id"]).status_code == 204
    assert post(client, receiver, "reports", kind="note", ref="5").status_code == 204
    assert jar(receiver, 3).json()["page"] == 2  # Reports removed the last page.
    remaining = jar(receiver).json()["notes"] + jar(receiver, 2).json()["notes"]
    assert len(remaining) == 27 and {"Finale 0", "Last day"}.isdisjoint(note["body"] for note in remaining)
    assert gifts(receiver).json() == [
        {key: value for key, value in note.items() if key != "body"} for note in remaining]
    at(6, 21)
    assert jar(receiver).json()["count"] == len(remaining)


def test_award_competition_ranks_include_first_and_third_place_ties():
    from app.awards import nominate
    from app.schemas import Standing

    metrics = {"a": 9, "b": 9, "c": 7, "d": 7, "e": 4}
    rows = {p: Standing(player=p, recipient=None, rank=0, score=0) for p in metrics}
    nominate(rows, "favorite", metrics)
    assert [(p, n.rank, n.points) for p, row in rows.items() for n in row.award_results] == [
        ("a", 1, 5), ("b", 1, 5), ("c", 3, 0), ("d", 3, 0)]
    nominate(rows, "cruel", metrics, lowest=True, joke=True)
    assert rows["e"].awards == ["cruel"]
    assert all(n.points == 0 for row in rows.values() for n in row.award_results if n.kind == "joke")


@pytest.mark.parametrize("late_evaluation", [False, True])
def test_award_commitment_excludes_day_one_and_requires_timely_evaluation(client, pair, pool, late_evaluation):
    giver, receiver, _ = pair
    gid = me(client, giver)["me"]
    for day in range(2, 6):
        at(day + 1)
        assert post(client, giver, "notes", day=day, body="Ordinary duty").status_code == 204
        mid = offer(client, giver)
        if day == 3:
            submit(client, receiver, mid)
            if not late_evaluation:
                assert rate_photo(client, giver, mid, 4).status_code == 204
    at(6, 17)
    standing = next(row for row in play(client, giver)["finale"]["standings"] if row["player"] == gid)
    assert standing["notes"] == 4
    assert standing["committed_days"] == (3 if late_evaluation else 4)
    assert ("committed" in standing["awards"]) == (not late_evaluation)


def test_award_reactions_freeze_before_late_write_and_bonus_snapshot_is_atomic(client, pair, pool, monkeypatch):
    from app import scoring
    from app.tables import evidence, finals, rooms

    giver, receiver, viewer = pair
    with pool.begin() as db:
        db.execute(rooms.update().where(rooms.c.id == giver["room_id"]).values(teasing=True))
    g, r = [me(client, key)["me"] for key in (giver, receiver)]
    one = offer(client, giver)
    two = offer(client, giver)
    submit(client, receiver, one)
    submit(client, receiver, two)
    with pool.connect() as db:
        photo = dict(db.execute(select(evidence.c.mission_id, evidence.c.photo_id)).all())
    at(2, 21)
    for actor, item, reaction in [
        (giver, one, "laugh"), (viewer, two, "heart"), (giver, two, "sick"), (receiver, one, "laugh"),
    ]:
        assert post(client, actor, "gallery/react", id=photo[item], reaction=reaction).status_code == 200
    at(6, 15)
    assert post(client, viewer, "vote", favorite=r).status_code == 204
    assert play(client, receiver)["finale"]["standings"] is None
    reveal = at(6, 17)
    original_notify = scoring.notify_players

    def interrupt(db, room_id, players, kind, key, now):
        if kind == "final_reveal":
            raise RuntimeError("final snapshot failure")
        return original_notify(db, room_id, players, kind, key, now)

    with monkeypatch.context() as patch:
        patch.setattr(scoring, "notify_players", interrupt)
        with pytest.raises(RuntimeError, match="final snapshot failure"):
            run(pool, reveal)
    with pool.connect() as db:
        assert db.scalar(select(finals.c.room_id)) is None
        assert db.scalar(select(score_events.c.event).where(score_events.c.event.startswith("award:"))) is None

    # A social write is the first request at reveal. It snapshots the earlier heart reaction.
    assert post(client, viewer, "gallery/react", id=photo[two], reaction="laugh").status_code == 200
    snapshot = play(client, receiver)["finale"]["standings"]
    rows = {row["player"]: row for row in snapshot}
    assert rows[r]["rank"] == 1
    assert {"joker", "loved", "favorite", "brave"} <= set(rows[r]["awards"])
    assert "puker" in rows[g]["awards"]
    assert {item["category"]: item["metric"] for item in rows[r]["award_results"] if item["category"] in
            ("joker", "loved")} == {"joker": 1, "loved": 1}
    history = client.get("/api/score-history", headers=headers(receiver)).json()
    bonuses = [entry for entry in history["entries"] if entry["action"] == "award"]
    assert len(bonuses) == len({entry["award"] for entry in bonuses}) and all(entry["amount"] == 5 for entry in bonuses)
    assert {entry["award"] for entry in bonuses} == set(rows[r]["awards"])
    assert history["score"] == rows[r]["score"]
    run(pool, reveal)
    run(pool, reveal)
    assert play(client, receiver)["finale"]["standings"] == snapshot


def test_preexisting_award_snapshot_is_never_recalculated(client, pair, pool):
    from app.tables import finals

    giver, _, _ = pair
    pid = me(client, giver)["me"]
    reveal = at(6, 17)
    legacy = [{"player": pid, "recipient": None, "rank": 1, "score": 42, "awards": ["golden", "committed"]}]
    with pool.begin() as db:
        db.execute(finals.insert().values(room_id=giver["room_id"], standings=legacy, settled_at=reveal))
    run(pool, reveal)
    row, = play(client, giver)["finale"]["standings"]
    assert row["awards"] == legacy[0]["awards"] and row["score"] == 42 and row["award_results"] == []
    with pool.connect() as db:
        assert db.scalar(select(finals.c.standings)) == legacy
        assert db.scalar(select(score_events.c.event).where(score_events.c.event.startswith("award:"))) is None


@pytest.mark.skipif(not POSTGRES, reason="requires PostgreSQL row locks")
def test_concurrent_award_finalization_applies_each_bonus_once(client, pair, pool):
    from app.tables import finals

    giver, receiver, host = pair
    r = me(client, receiver)["me"]
    at(6, 15)
    assert post(client, giver, "vote", favorite=r).status_code == 204
    reveal = at(6, 17)
    barrier = Barrier(3)

    def start(key):
        barrier.wait(timeout=5)
        if key is None:
            run(pool, reveal)
        else:
            assert play(client, key)["finale"]["standings"]

    with ThreadPoolExecutor(max_workers=3) as workers:
        list(workers.map(start, [giver, host, None]))
    with pool.connect() as db:
        assert db.scalar(select(func.count()).select_from(finals)) == 1
        assert db.execute(select(score_events.c.player_id, score_events.c.amount).where(
            score_events.c.event == "award:favorite")).all() == [(r, 5)]


def test_abandoned_counts_shortfalls_with_safety_and_finale_exclusions(client):
    keys, _ = lobby(client)
    appoint(client, keys)
    assert post(client, keys[0], "draw").status_code == 204
    at(2)
    by_id = {me(client, key)["me"]: key for key in keys}
    source = keys[0]
    source_view = me(client, source)
    recipient_id = next(p["id"] for p in source_view["members"]
                        if p["nickname"] == source_view["recipient"]["nickname"])
    recipient = by_id[recipient_id]
    for giver in keys[1:]:
        assert post(client, giver, "notes", day=1, body="One ordinary note").status_code == 204
        for _ in range(3):
            offer(client, giver)
    assert decision(client, recipient, offer(client, source), "protect").status_code == 204
    assert decision(client, recipient, offer(client, source), "reject").status_code == 204
    at(6, 14)
    assert post(client, source, "final-notes", recipient=recipient_id, body="Finale note").status_code == 204
    at(6, 17)
    row = next(row for row in play(client, recipient)["finale"]["standings"] if row["player"] == recipient_id)
    result, = [item for item in row["award_results"] if item["category"] == "abandoned"]
    assert result["rank"] == 1 and result["metric"] == 18 and result["points"] == 5


def test_host_publication_is_authorized_shared_and_idempotent(client, pair, pool):
    from app.tables import finals
    giver, receiver, host = pair
    at(6, 15)
    assert post(client, host, "finale-publish").status_code == 409
    assert post(client, giver, "finale-publish").status_code == 403
    at(6, 17)
    before = play(client, host)["finale"]
    assert before["standings"] and before["published"] is False
    snapshot = before["standings"]
    with pool.connect() as db:
        events = db.execute(select(score_events)).all()
    assert post(client, receiver, "finale-publish").status_code == 403
    assert post(client, host, "finale-publish").status_code == 204
    with pool.connect() as db:
        first = db.scalar(select(finals.c.published_at))
    at(6, 18)
    assert post(client, host, "finale-publish").status_code == 204
    for participant in pair:
        result = play(client, participant)["finale"]
        assert result["published"] is True and result["standings"] == snapshot
    with pool.connect() as db:
        assert db.scalar(select(finals.c.published_at)) == first
        assert db.execute(select(score_events)).all() == events


def test_top_four_award_nomination_boundary_includes_ties():
    from app.awards import nominate
    from app.schemas import Standing
    values = {"a": 9, "b": 8, "c": 7, "d": 6, "e": 6, "f": 1}
    rows = {p: Standing(player=p, recipient=None, rank=0, score=0) for p in values}
    nominate(rows, "favorite", values)
    assert [n.rank for row in rows.values() for n in row.award_results] == [1, 2, 3, 4, 4]
    assert [n.points for row in rows.values() for n in row.award_results] == [5, 0, 0, 0, 0]


def test_host_bonus_missions_are_independent_private_and_scored_once(client, pair, pool):
    from app.tables import bonus_missions
    from app.moderation import bonus_gallery_id

    giver, recipient, host = pair
    rid = me(client, recipient)["me"]
    assert post(client, giver, "bonus-missions", player_id=rid, custom="Extra").status_code == 403
    assert post(client, host, "bonus-missions", player_id="f" * 32, custom="Extra").status_code == 404
    for _ in range(3):
        offer(client, giver)
    before = play(client, host)["score"]
    at(2, 20)
    for _ in range(4):
        assert post(client, host, "bonus-missions", player_id=rid, custom="Find a leaf").status_code == 204
    received = play(client, recipient)
    assert len(received["bonus"]) == 4
    assert received["mission_limits"]["completions_left"] == 0  # Ordinary offers expired after 12 hours.
    assert play(client, giver)["mission_limits"]["assigned"] == 3
    assert play(client, host)["score"] == before
    mid = received["bonus"][0]["id"]
    path = "/api/bonus-evidence/" + mid
    assert client.post(path, headers=headers(giver), content=jpeg()).status_code == 404
    at(2, 21)
    assert client.post(path, headers=headers(recipient), content=jpeg()).status_code == 204
    assert play(client, giver)["next_attempt"] == 1
    review, = play(client, host)["bonus_reviews"]
    assert client.get("/api/bonus-evidence/" + review["id"], headers=headers(host)).status_code == 200
    assert client.get(path, headers=headers(giver)).status_code == 404
    assert post(client, giver, "bonus-evaluate", id=review["id"], rating=5).status_code == 404
    previous_score = play(client, recipient)["score"]
    assert post(client, host, "bonus-evaluate", id=review["id"], rating=5).status_code == 204
    assert play(client, recipient)["score"] == previous_score + 5
    assert post(client, host, "bonus-evaluate", id=review["id"], rating=1).status_code == 404
    assert mid not in {m["id"] for m in play(client, recipient)["received"]}
    at(3, 21)
    photos = client.get("/api/gallery/feed", headers=headers(giver)).json()
    assert any(photo["id"] == bonus_gallery_id(mid) and photo["day"] == 2 for photo in photos)
    run(pool, at(6, 17))
    row = next(row for row in play(client, recipient)["finale"]["standings"] if row["player"] == rid)
    assert row["completed"] == 0 and "brave" not in row["awards"]
    audit = client.get("/api/score-history", headers=headers(recipient)).json()
    assert [(entry["action"], entry["amount"]) for entry in audit["entries"] if entry["action"].startswith("bonus")] == [("bonus_rate", 5)]
    with pool.connect() as db:
        assert db.scalar(select(func.count()).select_from(bonus_missions)) == 4


def test_bonus_fallback_reporting_and_owner_deletion(client, pair, pool):
    giver, recipient, host = pair
    rid = me(client, recipient)["me"]
    assert post(client, host, "bonus-missions", player_id=rid, custom="Extra").status_code == 204
    mission, = play(client, recipient)["bonus"]
    path = "/api/bonus-evidence/" + mission["id"]
    assert client.post(path, headers=headers(recipient), content=jpeg()).status_code == 204
    review, = play(client, host)["bonus_reviews"]
    assert post(client, host, "reports", kind="photo", ref=review["id"]).status_code == 204
    assert client.get(path, headers=headers(recipient)).status_code == 404
    assert post(client, recipient, "withdraw", id=mission["id"]).status_code == 204
    run(pool, at(3))
    audit = client.get("/api/score-history", headers=headers(recipient)).json()
    assert not any(e["action"].startswith("bonus") for e in audit["entries"])
    assert post(client, host, "bonus-missions", player_id=rid, catalog_id=next(iter(play(client, host)["bonus_choices"]))).status_code == 204
    mission = play(client, recipient)["bonus"][-1]
    assert client.post("/api/bonus-evidence/" + mission["id"], headers=headers(recipient), content=jpeg()).status_code == 204
    run(pool, at(3, 12))
    run(pool, at(3, 12))
    audit = client.get("/api/score-history", headers=headers(recipient)).json()
    assert [e["amount"] for e in audit["entries"] if e["action"] == "bonus_auto"] == [3]


def test_bonus_self_assignment_final_cutoff_and_retention(client, pair, pool):
    from datetime import timedelta
    from app.tables import bonus_missions
    from app.moderation import bonus_gallery_id

    _, _, host = pair
    hid = me(client, host)["me"]
    at(6, 14)
    assert post(client, host, "bonus-missions", player_id=hid, custom="Host bonus").status_code == 204
    mission, = play(client, host)["bonus"]
    assert mission["deadline"] == "2030-01-06T15:00:00Z"
    assert client.post("/api/bonus-evidence/" + mission["id"], headers=headers(host), content=jpeg()).status_code == 204
    review, = play(client, host)["bonus_reviews"]
    assert review["deadline"] == "2030-01-06T15:00:00Z"
    boundary = at(6, 15)
    run(pool, boundary)
    assert post(client, host, "bonus-missions", player_id=hid, custom="After cutoff").status_code == 409
    assert play(client, host)["bonus"][0]["rating"] == 3
    photo = bonus_gallery_id(mission["id"])
    assert client.get("/api/gallery/" + photo, headers=headers(host)).status_code == 200
    expiry = at(6, 17) + timedelta(days=30)
    run(pool, expiry)
    app.dependency_overrides[utc_now] = lambda: expiry
    assert client.get("/api/gallery/" + photo, headers=headers(host)).status_code == 404
    with pool.connect() as db:
        assert db.execute(select(bonus_missions.c.jpeg, bonus_missions.c.thumbnail)).one() == (None, None)
