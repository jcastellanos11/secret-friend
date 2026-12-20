import assert from "node:assert/strict";
import test from "node:test";
import { loadGalleryPhoto } from "../src/galleryPhotos.ts";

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
