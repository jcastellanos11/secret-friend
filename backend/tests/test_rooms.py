from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from importlib import import_module
import os
from threading import Barrier
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
import pytest
import sqlalchemy as sa
from sqlalchemy.pool import StaticPool

from app.clock import utc_now
from app.db import database_engine
from app.main import app, attempts
from app.auth import digest, engine
from app.rooms import draw
from app.tables import accounts, assignments, players, rooms

POSTGRES = os.getenv("TEST_POSTGRES") == "1"
SETTINGS = dict(days=5, capacity=5, timezone="Europe/Istanbul", start_date="2030-01-02",
                minimum="0", maximum="20.50", currency="TRY")


@pytest.fixture
def original_pool():
    if POSTGRES:
        admin = database_engine()
        schema = "p1_" + uuid4().hex
        with admin.begin() as db:
            db.execute(sa.schema.CreateSchema(schema))
        test_engine = sa.create_engine(admin.url, connect_args={"options": f"-csearch_path={schema}"},
                                       hide_parameters=True)
    else:
        test_engine = sa.create_engine("sqlite://", poolclass=StaticPool,
                                       connect_args={"check_same_thread": False})
    try:
        with test_engine.begin() as db:
            if not POSTGRES:
                db.exec_driver_sql("PRAGMA foreign_keys=ON")
            with Operations.context(MigrationContext.configure(db)):
                import_module("migrations.versions.0001_rooms").upgrade()
        yield test_engine
    finally:
        test_engine.dispose()
        if POSTGRES:
            with admin.begin() as db:
                db.execute(sa.schema.DropSchema(schema, cascade=True))
            admin.dispose()


def upgrade_passwords(db):
    with Operations.context(MigrationContext.configure(db)):
        import_module("migrations.versions.0002_passwords").upgrade()


def upgrade_accounts(db):
    with Operations.context(MigrationContext.configure(db)):
        import_module("migrations.versions.0003_accounts").upgrade()


@pytest.fixture
def pool(original_pool):
    with original_pool.begin() as db:
        upgrade_passwords(db)
        upgrade_accounts(db)
        with Operations.context(MigrationContext.configure(db)):
            import_module("migrations.versions.0004_gameplay").upgrade()
            import_module("migrations.versions.0005_moderation").upgrade()
            import_module("migrations.versions.0006_finale").upgrade()
            import_module("migrations.versions.0007_notifications").upgrade()
            import_module("migrations.versions.0008_mission_resolution").upgrade()
            import_module("migrations.versions.0009_second_reviews").upgrade()
            import_module("migrations.versions.0010_compensation_missions").upgrade()
            import_module("migrations.versions.0011_gallery_social").upgrade()
            import_module("migrations.versions.0012_gallery_thumbnails").upgrade()
            import_module("migrations.versions.0013_parallel_missions").upgrade()
            import_module("migrations.versions.0014_grand_finale").upgrade()
            import_module("migrations.versions.0015_finale_note_gifts").upgrade()
            import_module("migrations.versions.0016_final_publication").upgrade()
            import_module("migrations.versions.0017_bonus_missions").upgrade()
        # Legacy gameplay fixtures exercise rooms active before rollout.
        db.execute(sa.text("UPDATE compensation_config SET activated_at = :when"),
                   {"when": "2099-01-01 00:00:00"})
    return original_pool


@pytest.fixture
def client(pool):
    app.dependency_overrides[engine] = lambda: pool
    app.dependency_overrides[utc_now] = lambda: datetime(2030, 1, 1, 20, 59, tzinfo=timezone.utc)
    attempts.clear()
    try:
        with TestClient(app) as c:
            yield c
    finally:
        attempts.clear()
        app.dependency_overrides.clear()


PASSWORD = "  Secret test  "
NEW = {"password": "new 🔑 password", "confirmation": "new 🔑 password"}


def profile(i):
    return dict(nickname=f"User{i}", avatar="🦊", wishlist=f"wish{i}")


def headers(keys):
    result = {"Authorization": "Bearer " + keys["session"]}
    if "room_id" in keys:
        result["X-Room-Id"] = keys["room_id"]
    return result


def register(client, username=None):
    name = username or uuid4().hex
    res = client.post("/api/register", json=dict(username=name, password=PASSWORD, confirmation=PASSWORD))
    assert res.status_code == 201, res.text
    return dict(username=name, **res.json())


def join(client, invite, i, user=None, **changes):
    return client.post("/api/join", headers=headers(user or register(client)),
                       json=dict(profile(i), invite=invite) | changes)


def me(client, keys):
    response = client.get("/api/me", headers=headers(keys))
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def lobby(client, size=4):
    owner = register(client)
    host = client.post("/api/rooms", headers=headers(owner), json=dict(**profile(0), settings=SETTINGS))
    assert host.status_code == 201, host.text
    keys = [owner | host.json()]
    invite = me(client, keys[0])["invite"]
    for i in range(1, size):
        user = register(client)
        r = join(client, invite.lower(), i, user)
        assert r.status_code == 201, r.text
        keys.append(user | r.json())
    return keys, invite


def appoint(client, keys):
    player_id = me(client, keys[1])["me"]
    assert client.post("/api/nominate", json={"player_id": player_id},
                       headers=headers(keys[0])).status_code == 204
    assert client.post("/api/draw", headers=headers(keys[0])).status_code == 409
    assert client.post("/api/accept", headers=headers(keys[1])).status_code == 204


def test_private_game(client, pool):
    keys, invite = lobby(client)
    preview = client.post("/api/preview", json={"invite": invite}).json()
    assert preview["maximum"] == "20.50" and "members" not in preview
    appoint(client, keys)
    host = headers(keys[0])
    assert client.post("/api/draw", headers=host).status_code == 204
    assert client.post("/api/draw", headers=host).status_code == 409
    assert not client.post("/api/preview", json={"invite": invite}).json()["can_join"]
    for i, old in enumerate(keys):
        keys[i] = old | client.post("/api/login", json=dict(
            username=old["username"], password=PASSWORD)).json()
        assert client.get("/api/me", headers=headers(old)).status_code == 401
    host = headers(keys[0])
    assert join(client, invite, 4).status_code == 409
    assert client.post("/api/wishlist", headers=host, json={"wishlist": "new"}).status_code == 204
    for key in keys:
        view = me(client, key)
        assert view["state"] == "scheduled" and view["recipient"] is None
        assert all(set(p) == {"id", "nickname", "avatar", "role"} for p in view["members"])
    app.dependency_overrides[utc_now] = lambda: datetime(2030, 1, 1, 21, tzinfo=timezone.utc)
    seen = set()
    for i, key in enumerate(keys):
        view = me(client, key)
        assert view["state"] == "active" and "giver" not in str(view)
        friend = view["recipient"]
        assert set(friend) == {"nickname", "avatar", "wishlist"}
        assert friend["nickname"] != f"User{i}"
        n = int(friend["nickname"][-1])
        assert friend["wishlist"] == (f"wish{n}" if n else "new")
        seen.add(n)
    assert seen == set(range(4))

    before = [me(client, key) for key in keys]
    assert client.post("/api/nickname", headers=host, json={"nickname": " USER1 "}).status_code == 409
    assert client.post("/api/nickname", headers=host,
                       json={"nickname": "River", "username": "changed"}).status_code == 422
    assert client.post("/api/nickname", headers=host, json={"nickname": " River "}).status_code == 204
    assert client.post("/api/wishlist", headers=host, json={"wishlist": "A private wish"}).status_code == 204
    for avatar in ("🐱", "🐶", "🐰", "🐨", "🦝", "🐧", "🦦", "🦄"):
        assert client.post("/api/avatar", headers=host, json={"avatar": avatar}).status_code == 204

    giver = next(key for key, view in zip(keys, before) if view["recipient"]["nickname"] == "User0")
    for key, old_view in zip(keys, before):
        view = me(client, key)
        assert view["me"] == old_view["me"] and view["play"]["score"] == old_view["play"]["score"]
        if key == giver:
            assert view["recipient"] == {"nickname": "River", "avatar": "🦄", "wishlist": "A private wish"}
        else:
            assert view["recipient"] == old_view["recipient"]
        if key != keys[0] and key != giver:
            assert "A private wish" not in str(view)

    account = client.get("/api/account", headers=host).json()
    assert account["username"] == keys[0]["username"]
    assert account["rooms"][0]["nickname"] == "River"
    assert client.post("/api/wishlist", headers=host, json={"wishlist": ""}).status_code == 204
    assert me(client, giver)["recipient"]["wishlist"] == ""
    with pool.connect() as db:
        rows = str(db.execute(sa.select(players)).all())
        assert all(k["session"] not in rows for k in keys)


def test_access_and_limits(client):
    keys, invite = lobby(client, 3)
    other, _ = lobby(client, 1)
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=headers({"session": invite})).status_code == 401
    for target in (other[0], keys[0]):
        assert client.post("/api/nominate", headers=headers(keys[0]),
                           json={"player_id": me(client, target)["me"]}).status_code == 403
    assert client.post("/api/accept", headers=headers(keys[2])).status_code == 403
    assert client.post("/api/draw", headers=headers(keys[1])).status_code == 403
    appoint(client, keys)
    assert client.post("/api/draw", headers=headers(keys[0])).status_code == 409
    duplicate = dict(profile(0), nickname=" USER0 ", invite=invite)
    assert client.post("/api/join", headers=headers(register(client)), json=duplicate).json()["detail"] == "taken"
    for i in (3, 4, 5):
        r = join(client, invite, i)
        assert r.status_code == (409 if i == 5 else 201)
    for _ in range(11):
        r = client.post("/api/login", json={})
    assert r.status_code == 429


@pytest.mark.parametrize("changes", [
    dict(days=4), dict(days=15), dict(capacity=3), dict(capacity=21),
    dict(timezone="bogus"), dict(minimum=21), dict(maximum=0), dict(currency=None),
    dict(start_date="2030-01-01"), dict(vote_time="20:00"),
])
def test_invalid_settings(client, changes):
    r = client.post("/api/rooms", headers=headers(register(client)), json=dict(profile(0), settings=SETTINGS | changes))
    assert r.status_code == 422


def test_draw():
    for n in range(4, 21):
        ids = list(map(str, range(n)))
        for _ in range(50):
            result = draw(ids)
            assert set(ids) == set(result)
            assert all(a != b for a, b in zip(ids, result))


@pytest.mark.skipif(not POSTGRES, reason="requires PostgreSQL row locks")
def test_concurrent_join_and_draw(client, pool):
    keys, invite = lobby(client)
    appoint(client, keys)
    fifth = register(client)
    barrier = Barrier(3)

    def send(action):
        barrier.wait(timeout=5)
        if action == "join":
            return join(client, invite, 4, fifth).status_code
        return client.post("/api/draw", headers=headers(keys[0])).status_code

    with ThreadPoolExecutor(3) as executor:
        joined, *draws = executor.map(send, ["join", "draw", "draw"])
    assert joined in (201, 409) and sorted(draws) == [204, 409]
    with pool.connect() as db:
        ids = set(db.scalars(sa.select(players.c.id)))
        pairs = db.execute(sa.select(assignments)).all()
        assert len(ids) == len(pairs) == 4 + (joined == 201)
        assert ids == {p.giver for p in pairs} == {p.recipient for p in pairs}


def test_preview_and_optional_gifts(client):
    r = client.post("/api/preview", json={"invite": "a" * 43})
    assert r.status_code == 404 and r.json() == {"detail": "invalid_invite"}
    settings = dict(days=14, capacity=20, start_date="2030-01-03", timezone="UTC")
    user = register(client)
    create = dict(profile(0), settings=settings)
    for changes in ({"role": "host"}, {"wishlist": "x" * 501}, {"avatar": "custom"}):
        assert client.post("/api/rooms", headers=headers(user), json=create | changes).status_code == 422
    keys = client.post("/api/rooms", headers=headers(user), json=create).json()
    invite = me(client, user | keys)["invite"]
    preview = client.post("/api/preview", json={"invite": invite}).json()
    assert preview["currency"] is None and preview["capacity"] == 20
    assert preview["days"] == 14 and preview["minimum"] is None


def test_room_scoped_constraints(client, pool):
    keys, _ = lobby(client)
    other, _ = lobby(client, 1)
    a, b, c, d, foreign = [me(client, key)["me"] for key in keys + other]
    with pool.begin() as db:
        room = db.scalar(sa.select(players.c.room_id).where(players.c.id == a))
        db.execute(assignments.insert().values(room_id=room, giver=a, recipient=b))
    for giver, recipient in [(b, b), (c, c), (a, c), (c, b), (d, foreign), (foreign, d)]:
        with pytest.raises(sa.exc.IntegrityError), pool.begin() as db:
            db.execute(assignments.insert().values(room_id=room, giver=giver, recipient=recipient))


def test_draw_is_atomic(client, pool, monkeypatch):
    keys, invite = lobby(client)
    appoint(client, keys)
    monkeypatch.setattr("app.rooms.draw", lambda ids: ids)
    result = client.post("/api/draw", headers=headers(keys[0]))
    assert result.status_code == 503 and result.json() == {"detail": "unavailable"}
    assert me(client, keys[0])["state"] == "lobby"
    with pool.connect() as db:
        assert db.execute(sa.select(assignments)).first() is None
    assert join(client, invite, 4).status_code == 201


def test_global_auth_and_recovery(client, pool):
    keys, _ = lobby(client, 1)
    user = keys[0]
    name = user["username"]
    form = dict(username=name.upper(), password=PASSWORD)
    assert client.post("/api/register", json=dict(form, confirmation=PASSWORD)).status_code == 409
    assert client.post("/api/register", json=dict(form, confirmation="oops")).status_code == 422
    assert client.post("/api/login", json=dict(form, password="wrong")).status_code == 401
    logged = client.post("/api/login", json=form).json()
    assert logged["recovery"] is None
    assert client.get("/api/account", headers=headers(user)).status_code == 401
    with pool.connect() as db:
        account = db.execute(sa.select(accounts)).one()
        assert account.recovery_hash == digest(user["recovery"])
        assert account.password_hash.startswith("scrypt-v1$")
    assert client.post("/api/reset-link", headers=headers(logged)).status_code == 404
    recover = dict(NEW, username=name, code=user["recovery"])
    code = client.post("/api/recovery-code", headers=headers(logged), json={"password": PASSWORD}).json()
    assert client.post("/api/recover", json=recover).status_code == 401
    recover["code"] = code["recovery"]
    fresh = client.post("/api/recover", json=recover).json()
    assert fresh["recovery"] != recover["code"]
    assert client.post("/api/recover", json=recover).status_code == 401
    assert client.get("/api/account", headers=headers(logged)).status_code == 401
    assert client.post("/api/login", json=form).status_code == 401
    assert client.post("/api/logout", headers=headers(fresh)).status_code == 204
    assert client.get("/api/account", headers=headers(fresh)).status_code == 401
    assert client.post("/api/login", json=dict(form, password=NEW["password"])).status_code == 200


def test_multiple_rooms_and_permissions(client):
    keys, first = lobby(client, 2)
    others, second = lobby(client, 1)
    assert len(first) == 6 and first != second
    user = keys[0]
    forged = dict(user, room_id=others[0]["room_id"])
    assert client.get("/api/me", headers=headers(forged)).status_code == 403
    assert client.post("/api/avatar", headers=headers(forged), json={"avatar": "🐸"}).status_code == 403
    assert client.post("/api/avatar", headers=headers(user), json={"avatar": "custom"}).status_code == 422
    assert client.post("/api/avatar", headers=headers(user), json={"avatar": "🐸"}).status_code == 204
    view = me(client, user)
    assert [m["id"] for m in view["members"] if m["avatar"] == "🐸"] == [view["me"]]
    assert client.post("/api/wishlist", headers=headers(forged), json={"wishlist": "x"}).status_code == 403
    assert client.post("/api/nickname", headers=headers(forged), json={"nickname": "River"}).status_code == 403
    assert join(client, first, 3, user).status_code == 409
    result = join(client, second, 2, user)
    assert result.status_code == 201
    assert me(client, user)["invite"] == first and me(client, forged)["invite"] is None
    assert client.post("/api/draw", headers=headers(forged)).status_code == 403
    memberships = client.get("/api/account", headers=headers(user)).json()["rooms"]
    assert {room["code"] for room in memberships} == {first, second}
    assert len(client.get("/api/account", headers=headers(keys[1])).json()["rooms"]) == 1


def test_populated_p1_migration(original_pool):
    with original_pool.begin() as db:
        old = sa.MetaData()
        old.reflect(bind=db, only=["players", "rooms", "assignments"])
        db.execute(old.tables["rooms"].insert().values(
            id="room", invite="a" * 43, days=7, capacity=4, timezone="UTC",
            start_date=datetime(2030, 1, 2).date(), vote_time=datetime(2030, 1, 8, 18).time(),
            reveal_time=datetime(2030, 1, 8, 20).time()))
        for i, role in enumerate(["host", "moderator", "player", "player"]):
            db.execute(old.tables["players"].insert().values(
                id=str(i), room_id="room", role=role, nickname=f"P{i}", name_key=f"p{i}",
                avatar="🐸", wishlist="Tea", session_hash=digest(f"s{i}"), recovery_hash=digest(f"r{i}")))
        db.execute(assignments.insert(), [
            dict(room_id="room", giver=str(i), recipient=str((i+1) % 4)) for i in range(4)
        ])

        def records():
            return {t.name: set(db.execute(sa.select(t)).all()) for t in old.tables.values()}

        before = records()
        upgrade_passwords(db)
        assert records() == before
        assert db.execute(sa.select(players.c.password_hash, players.c.reset_expires_at)).all() == [
            (None, None)
        ] * 4
        db.execute(old.tables["rooms"].insert().values(
            id="other", invite="b" * 43, days=7, capacity=4, timezone="UTC",
            start_date=datetime(2030, 1, 2).date(), vote_time=datetime(2030, 1, 8, 18).time(),
            reveal_time=datetime(2030, 1, 8, 20).time()))
        db.execute(old.tables["players"].insert().values(
            id="5", room_id="other", role="host", nickname="p0", name_key="p0", avatar="🐸",
            wishlist="", session_hash=digest("other"), recovery_hash=digest("old")))
        db.execute(sa.text("UPDATE players SET password_hash = 'old-hash' WHERE id = '5'"))
        upgrade_accounts(db)
        migrated = db.execute(sa.select(accounts).where(accounts.c.session_hash == digest("other"))).one()
        assert migrated.username == "p0~2" and migrated.password_hash == "old-hash"
        assert migrated.recovery_hash is None
        assert records()["assignments"] == before["assignments"]
        assert len(set(db.scalars(sa.select(players.c.account_id)))) == 5
        assert len(set(db.scalars(sa.select(accounts.c.name_key)))) == 5
        assert db.scalar(sa.select(rooms.c.invite).where(rooms.c.id == "room")) == "a" * 43
