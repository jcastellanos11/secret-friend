export const awards = {
  golden: ["🏆", "score"], favorite: ["💖", "favorites"], brave: ["🦁", "declined", "completed"],
  committed: ["📅", "committed_days"], disguise: ["🎭"], coolest: ["😎", "completed"],
  creative: ["🎨", "mean_rating"], sweetest: ["🍬", "notes"], solver: ["🔍"],
  ghost: ["👻", "notes"], lazy: ["🐼", "completed"], sleepy: ["😴", "assigned"],
  busted: ["💡"], chicken: ["🐔", "declined"], procrastinator: ["⏳", "unfinished"],
  judge: ["⚖️", "missed"], too_far: ["🌶️", "rejected_by_friend"],
  joker: ["😂"], loved: ["❤️"], generous: ["🎁"], abandoned: ["🏝️"], custom_creative: ["🎨"],
  salty: ["🧂"], dry: ["🌵"], puker: ["🤮"], cruel: ["🌶️"],
} as const;

export function awardTitleKey(id: string, ranked: boolean) {
  return (ranked && (id === "favorite" || id === "brave") ? "rankedAward_" : "award_") + id;
}
