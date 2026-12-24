import assert from "node:assert/strict";
import test from "node:test";
import { checkPassword, getHealth, destination, invitation, loadJarNotes, request, restoreSession, storeSession } from "../src/api.ts";
import { resources } from "../src/messages.ts";

test("all three languages cover the same labels", () => {
  assert.deepEqual(Object.keys(resources), ["en", "es", "tr"]);
  for (const { translation } of Object.values(resources)) {
    assert.deepEqual(Object.keys(translation).sort(), Object.keys(resources.en.translation).sort());
    assert.ok(Object.values(translation).every(value => value.trim()));
  }
});

test("health requests use the same-origin endpoint", async t => {
  const body = { status: "ok", timestamp: "2026-01-01T00:00:00Z" };
  t.mock.method(globalThis, "fetch", url => {
    assert.equal(url, "/health");
    return Response.json(body);
  });
  assert.deepEqual(await getHealth(), body);
});

test("HTTP failure and invalid health responses reject", async t => {
  const fetch = t.mock.method(globalThis, "fetch", () => new Response(null, { status: 503 }));
  await assert.rejects(getHealth(), /health_unavailable/);
  fetch.mock.mockImplementation(() => Response.json({ status: "ok" }));
  await assert.rejects(getHealth(), /invalid_health/);
});

test("room codes accept typed or pasted invitations, including legacy links", () => {
  assert.equal(invitation(" abc123 "), "ABC123");
  assert.equal(invitation("https://example.test/#invite=abc123"), "ABC123");
  assert.equal(invitation("#invite=" + "x".repeat(43)), "x".repeat(43));
  assert.throws(() => invitation("#reset=" + "x".repeat(43)), /invalid_link/);
  assert.throws(() => invitation("12345"), /invalid_link/);
});

test("context takes precedence over the ordinary sole-room shortcut", () => {
  const rooms = [{room_id: "first"}];
  assert.equal(destination(null, true, []), "rooms");
  assert.equal(destination(null, true, rooms), "room");
  assert.equal(destination(null, true, [...rooms, {room_id: "second"}]), "rooms");
  assert.equal(destination(null, false, rooms), "rooms");
  for (const intent of ["join", "create"]) {
    assert.equal(destination(intent, true, rooms), intent);
    assert.equal(destination(intent, false, []), intent);
  }
});

test("private credentials stay out of URLs and server errors are preserved", async t => {
  t.mock.method(globalThis, "fetch", (url, init) => {
    assert.equal(url, "/api/recover");
    assert.equal(init.method, "POST");
    assert.equal(JSON.parse(init.body).code, "private");
    assert.equal(init.cache, "no-store");
    return Response.json({detail: "unauthorized"}, {status: 401});
  });
  await assert.rejects(request("recover", {code: "private"}), /unauthorized/);
});

test("room actions authenticate via bearer and accept empty responses", async t => {
  t.mock.method(globalThis, "fetch", (url, init) => {
    assert.equal(url, "/api/draw");
    assert.equal(init.headers["X-Room-Id"], "room-id");
    assert.equal(init.headers.Authorization, "Bearer private");
    return new Response(null, {status: 204});
  });
  await request("draw", {}, "private", "room-id");
});

test("registration and reset count characters and preserve spaces", () => {
  assert.throws(() => checkPassword("🔑".repeat(7), "🔑".repeat(7)), /length/);
  assert.throws(() => checkPassword("password ", "password"), /mismatch/);
  checkPassword("🔑".repeat(8), "🔑".repeat(8));
});

test("all auth screens and server errors have a translation", () => {
  for (const {translation} of Object.values(resources)) {
    for (const key of ["login", "exit", "username", "register", "password", "confirmation",
      "forgot", "recover", "rotate", "backup", "recovery", "newPassword", "loginOnly", "length",
      "rooms", "roomCode", "username_taken", "already_joined", "invalid_credentials",
      "invalid_code", "unauthorized", "limited", "mismatch"]) {
      assert.ok(translation[key]?.trim(), key);
    }
  }
});

test("login needs no invitation and keeps credentials out of URLs", async t => {
  const body = {username: "player", password: "private password"};
  t.mock.method(globalThis, "fetch", (url, init) => {
    assert.equal(url, "/api/login");
    assert.equal(init.method, "POST");
    assert.deepEqual(JSON.parse(init.body), body);
    assert.equal(init.headers.Authorization, undefined);
    return Response.json({session: "session"});
  });
  assert.deepEqual(await request("login", body), {session: "session"});
});

test("the bearer survives a fresh tab and logout removes it", t => {
  function storage() {
    const values = new Map();
    return {
      getItem: key => values.get(key) ?? null,
      setItem: (key, value) => values.set(key, value),
      removeItem: key => values.delete(key),
    };
  }
  for (const key of ["localStorage", "sessionStorage"]) {
    const original = Object.getOwnPropertyDescriptor(globalThis, key);
    Object.defineProperty(globalThis, key, {configurable: true, writable: true, value: storage()});
    t.after(() => {
      if (original) Object.defineProperty(globalThis, key, original);
      else delete globalThis[key];
    });
  }
  sessionStorage.setItem("session", "legacy");
  assert.equal(restoreSession(), "legacy");
  storeSession("current");
  globalThis.sessionStorage = storage();
  assert.equal(restoreSession(), "current");
  storeSession();
  assert.equal(restoreSession(), undefined);
});

test("evidence sends only binary content with the session and room headers", async t => {
  const photo = new Blob(["image bytes"], {type: "image/jpeg"});
  t.mock.method(globalThis, "fetch", (url, init) => {
    assert.equal(url, "/api/evidence/opaque");
    assert.equal(init.body, photo);
    assert.equal(init.headers.Authorization, "Bearer secret");
    assert.equal(init.headers["X-Room-Id"], "current");
    assert.equal(init.headers["Content-Type"], "application/octet-stream");
    return new Response(null, {status: 204});
  });
  await request("evidence/opaque", photo, "secret", "current");
});


test("jar collects all ordinary and finale notes with bounded concurrent requests", async () => {
  const ordinary = Array.from({length: 14}, (_, i) => ({day: 14 - i, body: "Ordinary", sweet: "donut", final_id: null}));
  const finale = Array.from({length: 950}, (_, i) => ({day: 14, body: "Finale", sweet: "donut", final_id: String(i)}));
  const inbox = [...finale, ...ordinary];
  const called = [];
  let pending = 0;
  let peak = 0;
  const notes = await loadJarNotes(async page => {
    called.push(page);
    peak = Math.max(peak, ++pending);
    await Promise.resolve();
    pending--;
    return {page, pages: Math.ceil(inbox.length / 14), count: inbox.length,
      notes: inbox.slice((page - 1) * 14, page * 14)};
  });
  assert.deepEqual(notes, inbox.slice().reverse());
  assert.equal(new Set(called).size, 69);
  assert.equal(called.length, 69);
  assert.equal(peak, 4);
});

test("jar rejects a moving or incomplete inbox instead of presenting a partial collection", async () => {
  const note = {day: 1, body: "Ordinary", sweet: null, final_id: null};
  await assert.rejects(loadJarNotes(async page => ({page, pages: 2, count: page === 1 ? 2 : 1,
    notes: [note]})), /jar inbox changed/);
  await assert.rejects(loadJarNotes(async page => ({page, pages: 2, count: 2,
    notes: [note]})), /incomplete jar inbox/);
});
