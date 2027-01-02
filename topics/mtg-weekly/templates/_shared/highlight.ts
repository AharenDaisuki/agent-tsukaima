const DIMMED_OPACITY = 0.28;
const FULL_OPACITY = 1;

/** Dim every target except the one named by the active cue. */
export function highlightOpacity(
  active: string | null | undefined,
  id: string,
  knownIds?: Iterable<string>,
): number {
  if (!active) return FULL_OPACITY;
  if (knownIds) {
    const known = knownIds instanceof Set ? knownIds : new Set(knownIds);
    if (!known.has(active)) return FULL_OPACITY;
  }
  return active === id ? FULL_OPACITY : DIMMED_OPACITY;
}
