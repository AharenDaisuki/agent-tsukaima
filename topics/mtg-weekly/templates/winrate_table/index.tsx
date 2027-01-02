import { getVisual, type TemplateProps, useActiveCue, useEntrance, useTheme, visualData } from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";
import { FitText } from "../_shared/FitText";
import { highlightOpacity } from "../_shared/highlight";
import { MIDLINE_PCT, PAGE_PADDING, SMALL_SAMPLE_MATCHES } from "../_shared/layout";
import { Title } from "../_shared/Title";

const NAME_WIDTH_PX = 420;
const MATCH_WIDTH_PX = 140;
const BAR_HEIGHT_PX = 36;
const HALF_TRACK = 50;
const LOW_SAMPLE_OPACITY = 0.45;

type Row = { id?: string; archetype: string; win_rate_pct: number; matches: number };

function RowView({
  row,
  index,
  active,
  knownIds,
}: {
  row: Row;
  index: number;
  active: string | null;
  knownIds: string[];
}) {
  const theme = useTheme();
  const grow = useEntrance(theme.motion.entrance_frames + index * theme.motion.stagger_frames);
  const delta = row.win_rate_pct - MIDLINE_PCT;
  const width = (Math.abs(delta) / MIDLINE_PCT) * HALF_TRACK * grow;
  const positive = delta >= 0;
  const id = row.id ?? row.archetype;
  const faded = row.matches < SMALL_SAMPLE_MATCHES ? LOW_SAMPLE_OPACITY : 1;
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: theme.spacing.md,
        opacity: grow * faded * highlightOpacity(active, id, knownIds),
      }}
    >
      <div style={{ width: NAME_WIDTH_PX }}>
        <FitText text={row.archetype} size={theme.type_scale.body} style={{ fontWeight: 600 }} />
      </div>
      <div style={{ flex: 1, position: "relative", height: BAR_HEIGHT_PX, background: theme.colors.panel, borderRadius: theme.radii.sm }}>
        <div
          style={{
            position: "absolute",
            left: `${HALF_TRACK}%`,
            top: 0,
            bottom: 0,
            width: 2,
            background: theme.colors.muted,
          }}
        />
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: positive ? `${HALF_TRACK}%` : `${HALF_TRACK - width}%`,
            width: `${width}%`,
            background: positive ? theme.colors.positive : theme.colors.negative,
            borderRadius: theme.radii.sm,
          }}
        />
      </div>
      <div style={{ width: MATCH_WIDTH_PX, textAlign: "right", fontVariantNumeric: "tabular-nums", fontSize: theme.type_scale.body }}>
        {row.win_rate_pct.toFixed(1)}%
      </div>
      <div style={{ width: MATCH_WIDTH_PX, textAlign: "right", color: theme.colors.muted, fontSize: theme.type_scale.label }}>
        {row.matches} games
      </div>
    </div>
  );
}

export default function WinrateTable({ scene }: TemplateProps) {
  const visual = getVisual(scene, "chart");
  const { rows, subtitle } = visualData<{ rows: Row[]; subtitle?: string }>(visual);
  const cue = useActiveCue();
  const knownIds = rows.map((row) => row.id ?? row.archetype);
  return (
    <AbsoluteFill style={{ padding: PAGE_PADDING }}>
      <Title title={visual.caption || "Win Rate"} subtitle={subtitle} />
      <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
        {rows.map((row, index) => (
          <RowView
            key={row.archetype}
            row={row}
            index={index}
            active={cue?.target ?? null}
            knownIds={knownIds}
          />
        ))}
      </div>
    </AbsoluteFill>
  );
}
