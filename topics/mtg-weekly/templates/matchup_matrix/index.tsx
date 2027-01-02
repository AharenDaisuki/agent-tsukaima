import {
  getVisual,
  MS_PER_SEC,
  type Scene,
  type TemplateProps,
  useActiveCue,
  useTheme,
  visualData,
} from "@tsukaima/sdk";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { archetypeColor } from "../_shared/colors";
import { FitText } from "../_shared/FitText";
import { highlightOpacity } from "../_shared/highlight";
import { MIDLINE_PCT, PAGE_PADDING, SMALL_SAMPLE_MATCHES } from "../_shared/layout";
import { Title } from "../_shared/Title";

const NAME_COL_PX = 280;
const STAT_COL_PX = 120;
const CELL_HEIGHT_PX = 72;
const LOW_SAMPLE_OPACITY = 0.4;
const WIN_COLOR_SPAN = 20;
const HEX_RADIX = 16;
const HEX_PAIR = 2;
const FULL_OPACITY = 1;

type Cell = {
  id?: string;
  opponent: string;
  mirror: boolean;
  win_rate_pct?: number;
  matches?: number;
};
type Deck = { id?: string; archetype: string; win_rate_pct: number; matches: number; cells: Cell[] };
type Focus = { rowId: string | null; cellId: string | null };

function parseHex(color: string): [number, number, number] {
  const hex = color.startsWith("#") ? color.slice(1) : color;
  return [
    Number.parseInt(hex.slice(0, HEX_PAIR), HEX_RADIX),
    Number.parseInt(hex.slice(HEX_PAIR, HEX_PAIR * 2), HEX_RADIX),
    Number.parseInt(hex.slice(HEX_PAIR * 2, HEX_PAIR * 3), HEX_RADIX),
  ];
}

function mixHex(from: string, to: string, amount: number): string {
  const start = parseHex(from);
  const end = parseHex(to);
  const mixed = start.map((channel, index) =>
    Math.round(channel + (end[index] - channel) * amount),
  );
  return `#${mixed.map((channel) => channel.toString(HEX_RADIX).padStart(HEX_PAIR, "0")).join("")}`;
}

function cellFill(winRate: number, panel: string, positive: string, negative: string): string {
  if (winRate === MIDLINE_PCT) return panel;
  const depth = Math.min(1, Math.abs(winRate - MIDLINE_PCT) / WIN_COLOR_SPAN);
  return mixHex(panel, winRate > MIDLINE_PCT ? positive : negative, depth);
}

function cueTime(scene: Scene, charOffset: number, atMs: number | null | undefined): number {
  if (atMs !== null && atMs !== undefined) return atMs;
  const length = Math.max(scene.narration.length, 1);
  return Math.round((charOffset / length) * (scene.duration_ms ?? 0));
}

function matrixFocus(scene: Scene, decks: Deck[], nowMs: number, active: string | null): Focus {
  const rowIds = decks.map((deck) => deck.id ?? deck.archetype);
  const known = new Set(rowIds);
  for (const deck of decks) {
    for (const cell of deck.cells) {
      if (cell.id) known.add(cell.id);
    }
  }
  if (!active || !known.has(active)) return { rowId: null, cellId: null };
  if (!rowIds.includes(active)) return { rowId: null, cellId: active };

  const reached = scene.cues.filter((cue) => cueTime(scene, cue.char_offset, cue.at_ms) <= nowMs);
  const archetypeCues = reached.filter((cue) => rowIds.includes(cue.target));
  const previous = archetypeCues.length >= 2 ? archetypeCues[archetypeCues.length - 2].target : null;
  if (previous && previous !== active) {
    const row = decks.find((deck) => (deck.id ?? deck.archetype) === previous);
    const opponent = decks.find((deck) => (deck.id ?? deck.archetype) === active);
    const cell = row?.cells.find((item) => item.opponent === opponent?.archetype);
    if (cell?.id) return { rowId: previous, cellId: cell.id };
  }
  return { rowId: active, cellId: null };
}

export default function MatchupMatrix({ scene }: TemplateProps) {
  const theme = useTheme();
  const visual = getVisual(scene, "chart");
  const { decks, subtitle } = visualData<{ decks: Deck[]; subtitle?: string }>(visual);
  const cue = useActiveCue();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const nowMs = (frame / fps) * MS_PER_SEC;
  const names = decks.map((deck) => deck.archetype);
  const rowIds = decks.map((deck) => deck.id ?? deck.archetype);
  const knownIds = [
    ...rowIds,
    ...decks.flatMap((deck) => deck.cells.flatMap((cell) => (cell.id ? [cell.id] : []))),
  ];
  const focus = matrixFocus(scene, decks, nowMs, cue?.target ?? null);

  return (
    <AbsoluteFill style={{ padding: PAGE_PADDING }}>
      <Title title={visual.caption || "Matchup Matrix"} subtitle={subtitle} />
      <div style={{ display: "flex", gap: 8, marginBottom: 8, paddingLeft: NAME_COL_PX + STAT_COL_PX }}>
        {names.map((name) => (
          <div key={name} style={{ flex: 1 }}>
            <FitText text={name} size={18} style={{ color: archetypeColor(name) }} />
          </div>
        ))}
      </div>
      {decks.map((deck) => {
        const id = deck.id ?? deck.archetype;
        const rowOpacity = focus.cellId
          ? focus.rowId === id
            ? FULL_OPACITY
            : highlightOpacity(focus.rowId, id, rowIds)
          : highlightOpacity(cue?.target, id, knownIds);
        return (
          <div
            key={deck.archetype}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 8,
              marginBottom: 8,
              opacity: rowOpacity,
            }}
          >
            <div style={{ width: NAME_COL_PX }}>
              <FitText
                text={deck.archetype}
                size={theme.type_scale.label}
                style={{ fontWeight: 700, color: archetypeColor(deck.archetype) }}
              />
            </div>
            <div style={{ width: STAT_COL_PX, fontVariantNumeric: "tabular-nums" }}>
              {deck.win_rate_pct.toFixed(1)}%
              <div style={{ color: theme.colors.muted, fontSize: 18 }}>{deck.matches} games</div>
            </div>
            {deck.cells.map((cell) => {
              const faded =
                (cell.matches ?? 0) < SMALL_SAMPLE_MATCHES && !cell.mirror && cell.win_rate_pct !== undefined;
              const cellId = cell.id ?? cell.opponent;
              const cellOpacity = focus.cellId
                ? highlightOpacity(focus.cellId, cellId, knownIds)
                : FULL_OPACITY;
              const fill =
                cell.mirror || cell.win_rate_pct === undefined
                  ? theme.colors.panel
                  : cellFill(
                      cell.win_rate_pct,
                      theme.colors.panel,
                      theme.colors.positive,
                      theme.colors.negative,
                    );
              return (
                <div
                  key={cell.opponent}
                  style={{
                    flex: 1,
                    height: CELL_HEIGHT_PX,
                    borderRadius: theme.radii.sm,
                    background: fill,
                    display: "flex",
                    flexDirection: "column",
                    alignItems: "center",
                    justifyContent: "center",
                    opacity: (faded ? LOW_SAMPLE_OPACITY : FULL_OPACITY) * cellOpacity,
                    color: theme.colors.text,
                  }}
                >
                  {cell.mirror ? (
                    "Mirror"
                  ) : cell.win_rate_pct === undefined ? (
                    "—"
                  ) : (
                    <>
                      <div>{cell.win_rate_pct.toFixed(1)}%</div>
                      <div style={{ fontSize: 16, color: theme.colors.text }}>{cell.matches}</div>
                    </>
                  )}
                </div>
              );
            })}
          </div>
        );
      })}
    </AbsoluteFill>
  );
}
