import assert from "node:assert/strict";
import test from "node:test";
import { createServer } from "vite";
import { jarHeight, jarSlots, jarWidth, layoutJarGifts } from "../src/jarArtwork.ts";

test("share layout keeps every gift inside the glass, including a full room's collection", () => {
  for (const width of [720, 990]) {
    const height = width * jarHeight / jarWidth;
    assert.equal(layoutJarGifts(0, width, height).positions.length, 0);
    assert.deepEqual(layoutJarGifts(14, width, height).positions,
      jarSlots.map(([x, y]) => [width * x / 100, height * y / 100]));

    let lastSize = Infinity;
    // A 20-player room allows up to 19 × 50 finale gifts and 14 ordinary gifts.
    for (const count of [15, 29, 50, 250, 964]) {
      const {size, positions} = layoutJarGifts(count, width, height);
      assert.equal(positions.length, count);
      assert.ok(size > 0 && size <= lastSize);
      lastSize = size;
      for (const [index, [x, y]] of positions.entries()) {
        assert.ok(x - size / 2 >= width * .244 && x + size / 2 <= width * .746);
        assert.ok(y - size / 2 >= height * .38 && y + size / 2 <= height * .89);
        assert.ok(y - size / 2 >= height * .52 || x + size / 2 <= width * .53);
        assert.ok(y + size / 2 <= height * .83 || (x - size / 2 >= width * .32 && x + size / 2 <= width * .68));
        assert.ok(positions.slice(index + 1).every(([otherX, otherY]) =>
          Math.abs(otherX - x) >= size || Math.abs(otherY - y) >= size));
      }
    }
  }
});

test("square and story canvases draw every selected emoji including duplicates", async () => {
  const vite = await createServer({configFile: false, appType: "custom",
    server: {middlewareMode: true, hmr: false, ws: false}});
  try {
    const {drawJarShare} = await vite.ssrLoadModule("/src/drawJarShare.ts");
    const expected = Array.from({length: 57}, (_, i) => ["🍩", "🫶", "💌"][i % 3]);
    for (const story of [false, true]) {
      const text = [];
      const ctx = {
        fillRect() {}, strokeRect() {}, beginPath() {}, arc() {}, fill() {}, drawImage() {},
        fillText(value) { text.push(value); },
      };
      const canvas = {getContext: () => ctx};
      drawJarShare(canvas, {}, {theme: "cozy", story, title: "Sweet Jar", message: "",
        name: "", avatar: "", count: "", origin: "https://example.test", gifts: expected});
      assert.equal(canvas.width, 1080);
      assert.equal(canvas.height, story ? 1920 : 1080);
      assert.deepEqual(text.slice(1, -1), expected);
    }
  } finally {
    await vite.close();
  }
});
