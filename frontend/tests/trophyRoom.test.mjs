import assert from "node:assert/strict";
import test from "node:test";
import {createElement as h} from "react";
import {renderToStaticMarkup as render} from "react-dom/server";
import i18next from "i18next";
import {createServer} from "vite";
import {resources} from "../src/messages.ts";

const award = (category, kind, rank, metric, winner, points) => ({category, kind, rank, metric, winner, points});
const standings = [
  {player: "a", recipient: "b", rank: 1, score: 50, awards: ["favorite", "chicken"], award_results: [
    award("favorite", "positive", 1, 7, true, 3),
    award("chicken", "joke", 1, 5, true, 0),
  ]},
  {player: "b", recipient: "c", rank: 1, score: 50, awards: ["favorite"], award_results: [
    award("favorite", "positive", 1, 7, true, 3),
    award("chicken", "joke", 3, 2, false, 0),
  ]},
  {player: "c", recipient: "d", rank: 3, score: 21, awards: [], award_results: [
    award("favorite", "positive", 3, 2, false, 0),
  ]},
  {player: "d", recipient: "a", rank: 4, score: 17, awards: []},
];
const members = [["a", "Alice", "🐱"], ["b", "Bob", "🦊"], ["c", "Cem", "🦉"], ["d", "Dora", "🐼"]]
  .map(([id, nickname, avatar]) => ({id, nickname, avatar, role: "player"}));
const data = {
  me: "b", members, recipient: null, settings: {days: 5, timezone: "Europe/Istanbul"},
};

test("the Trophy Room preserves shared podium ranks, saved winners, and points", async () => {
  const vite = await createServer({configFile: false, appType: "custom",
    server: {middlewareMode: true, hmr: false, ws: false}});
  try {
    const {trophyResults} = await vite.ssrLoadModule("/src/trophyResults.ts");
    const {TrophyRoom, TrophyAwardDetails} = await vite.ssrLoadModule("/src/TrophyRoom.tsx");
    const results = trophyResults(standings, "b");
    assert.deepEqual(results.podium.map(([rank, rows]) => [rank, rows.map(row => row.player)]),
      [[1, ["a", "b"]], [3, ["c"]]]);
    assert.deepEqual(results.personal.map(award => award.id), ["favorite"]);
    assert.deepEqual(results.jokes.map(award => award.id), ["chicken"]);
    assert.deepEqual(results.positive[0].winners.map(entry => entry.row.player), ["a", "b"]);
    assert.deepEqual(results.positive[0].nominees.map(entry => entry.result.rank), [1, 1, 3]);

    const legacy = trophyResults([{...standings[0], awards: ["golden", "busted"], award_results: undefined}], "a");
    assert.equal(legacy.positive[0].ranked, false);
    assert.deepEqual(legacy.positive[0].nominees, []);
    assert.equal(legacy.jokes[0].winners[0].result, undefined);

    for (const lng of ["en", "es", "tr"]) {
      await i18next.init({lng, resources});
      const page = render(h(TrophyRoom, {standings, data, roomId: "test", revision: 0, replay() {}}));
      assert.ok(page.includes(i18next.t("trophyCollection")));
      assert.ok(page.includes(i18next.t("scoreHistory")));
      assert.ok(page.includes(i18next.t("ceremonyReplay")));
      assert.match(page, /data-place="1".*Alice.*Bob.*data-place="3".*Cem/);
      assert.doesNotMatch(page, /data-place="2"|<dialog/);
      assert.match(page, /trophy-award-showcase award-gold/);
      assert.match(page, /trophy-award-showcase award-blue/);
      const detail = render(h(TrophyAwardDetails, {
        award: results.positive[0], name: id => members.find(member => member.id === id).nickname,
      }));
      assert.ok(detail.includes(i18next.t("rankedCriterion_favorite")));
      assert.ok(detail.includes(i18next.t("ceremonyNominees")));
      assert.ok(detail.includes(i18next.t("ceremonyWinners")));
      assert.equal((detail.match(/\+3/g) ?? []).length, 2);
      assert.match(detail, /7 · /);
      assert.match(detail, /Cem.*#3/);
    }
  } finally {
    await vite.close();
  }
});

test("Home shows a Trophy Room shortcut only when the final snapshot is available", async () => {
  const vite = await createServer({configFile: false, appType: "custom",
    server: {middlewareMode: true, hmr: false, ws: false}});
  try {
    const {Game} = await vite.ssrLoadModule("/src/Game.tsx");
    await i18next.init({lng: "en", resources});
    const page = snapshot => render(h(Game, {
      roomId: "test", roomRefresh: 0, view: "dashboard", go() {}, action() {},
      data: {...data, play: {
        day: 0, score: 17, sent: [], received: [], sent_notes: [], received_notes: [], warnings: [],
        hidden_photos: [], mission_limits: {assigned: 0, assignments: 3, completions_left: 0},
        finale: {standings: snapshot, voting: false, published: true},
      }},
    }));
    assert.ok(page(standings).includes(i18next.t("trophyRoom")));
    assert.ok(!page(null).includes(i18next.t("trophyRoom")));
  } finally {
    await vite.close();
  }
});
