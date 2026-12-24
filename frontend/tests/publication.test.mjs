import assert from "node:assert/strict";
import test from "node:test";
import {createElement as h} from "react";
import {renderToStaticMarkup as render} from "react-dom/server";
import i18next from "i18next";
import {createServer} from "vite";
import {resources} from "../src/messages.ts";

test("unpublished results show waiting to participants and a ceremony entry to the host", async () => {
  const vite = await createServer({configFile: false, appType: "custom",
    server: {middlewareMode: true, hmr: false, ws: false}});
  try {
    globalThis.sessionStorage = globalThis.localStorage = {getItem: () => null};
    const {Room} = await vite.ssrLoadModule("/src/Room.tsx");
    const members = [{id: "a", nickname: "Host", avatar: "🐱", role: "host"},
      {id: "b", nickname: "Participant", avatar: "🦊", role: "player"}];
    const standings = [{player: "a", recipient: "b", rank: 1, score: 456,
      awards: ["favorite"], award_results: [{category: "favorite", kind: "positive", winner: true, points: 5, rank: 1, metric: 7}]}];
    const props = {roomId: "test", roomRefresh: 0, action() {}, go() {}, username: "User", back() {}, logout() {}, rotate() {}};
    for (const lng of ["en", "es", "tr"]) {
      await i18next.init({lng, resources});
      const page = (me, view, published) => render(h(Room, {...props, view,
        data: {members, me, settings: {timezone: "UTC"}, play: {finale: {standings, published}}}}));
      for (const view of ["dashboard", "results", "ceremony", "voting"]) {
        const participant = page("b", view, false);
        assert.ok(participant.includes(i18next.t("ceremonyWaiting")));
        assert.doesNotMatch(participant, /456|trophy-leaderboard|score-history|<dialog/);
      }
      assert.ok(page("a", "dashboard", false).includes(i18next.t("ceremonyStart")));
      assert.match(page("a", "ceremony", false), /<dialog/);
      const published = page("b", "results", true);
      assert.match(published, /456|trophy-leaderboard/);
      assert.ok(published.includes(i18next.t("scoreHistory")));
      assert.match(page("b", "ceremony", true), /<dialog/);
    }
  } finally {
    await vite.close();
  }
});
