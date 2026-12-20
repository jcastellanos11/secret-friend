import assert from "node:assert/strict";
import test from "node:test";
import { createGalleryCache, galleryIndex, gallerySwipe, loadGalleryPhoto } from "../src/galleryPhotos.ts";

test("27 gallery images load with at most three concurrent requests", async () => {
  const signal = new AbortController().signal;
  let active = 0;
  let peak = 0;
  const photos = await Promise.all(Array.from({length: 27}, (_, index) => loadGalleryPhoto(async () => {
    peak = Math.max(peak, ++active);
    await new Promise(resolve => setImmediate(resolve));
    active--;
    return new Response(String(index));
  }, signal)));
  assert.equal(peak, 3);
  assert.deepEqual(await Promise.all(photos.map(photo => photo.text())), Array.from({length: 27}, (_, i) => String(i)));
});

test("gallery retries 429 responses but never retries authorization or missing photo errors", async () => {
  const signal = new AbortController().signal;
  let attempts = 0;
  const photo = await loadGalleryPhoto(async () => ++attempts === 1 ?
    new Response(null, {status: 429, headers: {"Retry-After": "0"}}) : new Response("photo"), signal);
  assert.equal(await photo.text(), "photo");
  assert.equal(attempts, 2);

  for (const [status, error] of [[401, /unauthorized/], [403, /forbidden/], [404, /not_found/]]) {
    attempts = 0;
    await assert.rejects(loadGalleryPhoto(async () => {
      attempts++;
      return new Response(null, {status});
    }, signal), error);
    assert.equal(attempts, 1);
  }
});

test("carousel arrows, keyboard and horizontal swipes stay within the selected day", () => {
  assert.equal(galleryIndex(0, 27, "ArrowLeft"), 0);
  assert.equal(galleryIndex(26, 27, "ArrowRight"), 26);
  assert.equal(galleryIndex(5, 27, "Home"), 0);
  assert.equal(galleryIndex(5, 27, "End"), 26);
  assert.equal(galleryIndex(5, 27, gallerySwipe(-60, 5)), 6);
  assert.equal(galleryIndex(5, 27, gallerySwipe(60, 5)), 4);
  assert.equal(gallerySwipe(48, 90), null);
  assert.equal(gallerySwipe(10, 2), null);
});

test("private gallery cache downloads lazily, reuses adjacent preloads and evicts removed photos", async () => {
  const requested = [];
  const cache = createGalleryCache(async id => {
    requested.push(id);
    return new Response(id);
  });
  cache.retain(Array.from({length: 27}, (_, i) => String(i)));
  assert.deepEqual(requested, []);
  const [displayed, preload] = await Promise.all([cache.get("0"), cache.get("0")]);
  assert.equal(displayed, preload);
  const adjacent = await cache.get("1");
  assert.equal(await cache.get("1"), adjacent);
  assert.deepEqual(requested, ["0", "1"]);
  cache.retain(["1"]);
  await assert.rejects(cache.get("0"), /not_found/);
  cache.retain(["0", "1"]);
  assert.notEqual(await cache.get("0"), displayed);
  const anotherRoom = createGalleryCache(async id => new Response("other " + id));
  await assert.rejects(anotherRoom.get("1"), /not_found/);
  anotherRoom.retain(["1"]);
  assert.equal(await (await anotherRoom.get("1")).text(), "other 1");
  cache.retain([]);
  await assert.rejects(cache.get("1"), /not_found/);
});
