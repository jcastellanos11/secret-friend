import assert from "node:assert/strict";
import test from "node:test";
import { getHealth } from "../src/api.ts";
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
