import type { AwardNomination, Standing } from "./api";

type Chapter = AwardNomination["kind"];
type AwardScene = {category: string; chapter: Chapter};
export type CeremonyScene =
  | {kind: "welcome"}
  | {kind: "jokes"}
  | {kind: "leaderboard"}
  | ({kind: "intro"} & AwardScene)
  | ({kind: "nominees"; players: string[]} & AwardScene)
  | ({kind: "winners"; winners: {player: string; metric: number; points: number}[]} & AwardScene);

const order = ["committed", "favorite", "joker", "loved", "generous", "abandoned",
  "custom_creative", "brave", "ghost", "chicken", "salty", "dry", "puker", "cruel"];

export function ceremonyStory(standings: Standing[] | null): CeremonyScene[] {
  if (!standings) return [];
  const chapters = {positive: new Map<string, (AwardNomination & {player: string})[]>(),
    joke: new Map<string, (AwardNomination & {player: string})[]>()};
  for (const row of standings) {
    for (const award of row.award_results ?? []) {
      const categories = chapters[award.kind];
      const entries = categories.get(award.category) ?? [];
      entries.push({...award, player: row.player});
      categories.set(award.category, entries);
    }
  }

  const scenes: CeremonyScene[] = [{kind: "welcome"}];
  for (const chapter of ["positive", "joke"] as const) {
    const categories = chapters[chapter];
    let started = false;
    for (const category of order) {
      const entries = categories.get(category);
      if (!entries?.length) continue;
      const winners = entries.filter(award => award.winner)
        .map(({player, metric, points}) => ({player, metric, points}));
      // The server can suppress a winner after expulsion. Never promote a nominee.
      if (!winners.length) continue;
      if (chapter === "joke" && !started) scenes.push({kind: "jokes"});
      started = true;
      scenes.push(
        {kind: "intro", category, chapter},
        // Omit outcome fields and keep the nominee order independent of the leaderboard.
        {kind: "nominees", category, chapter, players: entries.map(entry => entry.player).sort()},
        {kind: "winners", category, chapter, winners},
      );
    }
  }
  scenes.push({kind: "leaderboard"});
  return scenes;
}
