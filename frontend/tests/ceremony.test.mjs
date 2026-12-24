import assert from "node:assert/strict";
import test from "node:test";
import {createElement as h} from "react";
import {renderToStaticMarkup as render} from "react-dom/server";
import i18next from "i18next";
import {createServer} from "vite";
import {ceremonyStory} from "../src/ceremonyStory.ts";
import {resources} from "../src/messages.ts";

const award = (category, kind, rank, metric, winner, points = 0) => ({category, kind, rank, metric, winner, points});
const standings = [
  {player: "player-b", rank: 1, score: 84, award_results: [
    award("favorite", "positive", 1, 7, true, 3),
    award("chicken", "joke", 1, 4, true),
  ]},
  {player: "player-a", rank: 2, score: 77, award_results: [award("favorite", "positive", 1, 7, true, 3)]},
  {player: "player-c", rank: 3, score: 65, award_results: [
    award("favorite", "positive", 3, 2, false),
    award("generous", "positive", 1, 5, false),
  ]},
];

test("the story leaves an unrevealed snapshot closed and supports older revealed rooms", () => {
  assert.deepEqual(ceremonyStory(null), []);
  assert.deepEqual(ceremonyStory([{player: "legacy", awards: ["golden"]}]).map(s => s.kind),
    ["welcome", "leaderboard"]);
});

test("nominees omit ranks, metrics, points and winners; the reveal uses all persisted ties", () => {
  const story = ceremonyStory(standings);
  assert.deepEqual(story.map(s => s.kind),
    ["welcome", "intro", "nominees", "winners", "jokes", "intro", "nominees", "winners", "leaderboard"]);
  assert.deepEqual(story[2], {kind: "nominees", category: "favorite", chapter: "positive",
    players: ["player-a", "player-b", "player-c"]});
  assert.deepEqual(story[3].winners, [
    {player: "player-b", metric: 7, points: 3}, {player: "player-a", metric: 7, points: 3},
  ]);
  assert.deepEqual(story[7].winners, [{player: "player-b", metric: 4, points: 0}]);
  assert.equal(story.some(s => s.category === "generous"), false, "no promotion when the winner is absent");
});

test("ceremony slides render saved scores and localized standalone scenes without spoilers", async () => {
  const vite = await createServer({configFile: false, appType: "custom",
    server: {middlewareMode: true, hmr: false, ws: false}});
  try {
    const {Ceremony, CeremonySlide} = await vite.ssrLoadModule("/src/Ceremony.tsx");
    const members = [{id: "player-a", nickname: "Alice", avatar: "🐱"},
      {id: "player-b", nickname: "Bob", avatar: "🦊"}, {id: "player-c", nickname: "Cem", avatar: "🦉"}];
    const scenes = ceremonyStory(standings);
    for (const lng of ["en", "es", "tr"]) {
      await i18next.init({lng, resources});
      const slide = scene => render(h(CeremonySlide, {scene, standings, members}));
      const first = render(h(Ceremony, {standings, members, finish() {}}));
      assert.ok(first.includes(i18next.t("ceremonyWelcome")));
      assert.ok(first.includes(i18next.t("ceremonyAuto")));
      assert.ok(first.includes(i18next.t("ceremonySkip")));
      assert.doesNotMatch(first, /Bob|Alice|Cem|84/);
      const nominees = slide(scenes[2]);
      assert.match(nominees, /Alice.*Bob.*Cem/);
      assert.doesNotMatch(nominees, /\+3|84|data-first/);
      const winners = slide(scenes[3]);
      assert.match(winners, /Bob.*Alice/);
      assert.doesNotMatch(winners, /Cem/);
      assert.equal((winners.match(/\+3/g) ?? []).length, 2);
      assert.ok(winners.includes(i18next.t("ceremonyMetric_favorite")));
      const leaderboard = slide(scenes.at(-1));
      assert.match(leaderboard, /#1.*Bob.*84.*#2.*Alice.*77.*#3.*Cem.*65/);
      const reorderedSnapshot = [standings[2], standings[0], standings[1]];
      assert.match(render(h(CeremonySlide, {scene: scenes.at(-1), standings: reorderedSnapshot, members})),
        /#3.*Cem.*65.*#1.*Bob.*84.*#2.*Alice.*77/);
    }
  } finally {
    await vite.close();
  }
});
