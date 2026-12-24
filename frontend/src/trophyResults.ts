import type {AwardNomination, Standing} from "./api";
import {awards} from "./awardPresentation";

type AwardId = keyof typeof awards;
type AwardEntry = {row: Standing; result?: AwardNomination};
type RankedEntry = {row: Standing; result: AwardNomination};
export type TrophyAward = {
  id: AwardId;
  palette: "award-blue" | "award-gold";
  ranked: boolean;
  nominees: RankedEntry[];
  winners: AwardEntry[];
};

const legacyJokes = new Set(["ghost", "lazy", "sleepy", "busted", "chicken", "procrastinator", "judge", "too_far"]);

export function trophyResults(standings: Standing[], me: string) {
  const groups = new Map<AwardId, TrophyAward>();
  const podium = new Map<number, Standing[]>();

  function add(row: Standing, id: string, result?: AwardNomination) {
    if (!Object.hasOwn(awards, id)) return;
    const category = id as AwardId;
    const palette = (result ? result.kind === "joke" : legacyJokes.has(id)) ? "award-blue" : "award-gold";
    const group = groups.get(category) ?? {id: category, palette, ranked: Boolean(result), winners: [], nominees: []};
    const entry = {row, result};
    if (result) group.nominees.push({row, result});
    if (!result || result.winner) group.winners.push(entry);
    groups.set(category, group);
  }

  for (const row of standings) {
    if (row.rank >= 1 && row.rank <= 3) {
      const place = podium.get(row.rank) ?? [];
      place.push(row);
      podium.set(row.rank, place);
    }
    if (row.award_results?.length) {
      for (const result of row.award_results) add(row, result.category, result);
    } else {
      for (const id of row.awards) add(row, id);
    }
  }

  const savedAwards = [...groups.values()];
  for (const group of savedAwards) {
    group.nominees.sort((a, b) => a.result.rank - b.result.rank);
  }
  return {
    podium: [...podium.entries()].sort(([a], [b]) => a - b),
    personal: savedAwards.filter(group => group.winners.some(entry => entry.row.player === me)),
    positive: savedAwards.filter(group => group.palette === "award-gold"),
    jokes: savedAwards.filter(group => group.palette === "award-blue"),
  };
}
