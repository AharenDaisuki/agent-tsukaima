const PALETTE = ["#e3b45a", "#6f8fb8", "#5fcf95", "#ef7b72", "#c084fc", "#38bdf8", "#fb923c", "#a3e635"];
const HASH_MULTIPLIER = 31;

/** Stable color for an archetype so bars, scatter, and the matrix match. */
export function archetypeColor(name: string): string {
  let hash = 0;
  for (const char of name) {
    hash = (hash * HASH_MULTIPLIER + char.charCodeAt(0)) >>> 0;
  }
  return PALETTE[hash % PALETTE.length];
}
