import {
  getVisual,
  type TemplateProps,
  useActiveCue,
  useEntrance,
  useTheme,
  visualData,
} from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";
import { archetypeColor } from "../_shared/colors";
import { CountUp } from "../_shared/CountUp";
import { Delta } from "../_shared/Delta";
import { FitText } from "../_shared/FitText";
import { highlightOpacity } from "../_shared/highlight";
import { PAGE_PADDING, PERCENT_SCALE } from "../_shared/layout";
import { Title } from "../_shared/Title";

const BAR_HEIGHT_PX = 44;
const NAME_WIDTH_PX = 420;
const VALUE_WIDTH_PX = 140;
const RANK_WIDTH_PX = 88;

type Row = {
  id?: string;
  archetype: string;
  share_pct: number;
  delta_pct: number;
  previous_rank?: number;
};

function Bar({
  row,
  max,
  index,
  active,
  knownIds,
}: {
  row: Row;
  max: number;
  index: number;
  active: string | null;
  knownIds: string[];
}) {
  const theme = useTheme();
  const grow = useEntrance(theme.motion.entrance_frames + index * theme.motion.stagger_frames);
  const id = row.id ?? row.archetype;
  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        gap: theme.spacing.md,
        opacity: grow * highlightOpacity(active, id, knownIds),
      }}
    >
      <div style={{ width: NAME_WIDTH_PX }}>
        <FitText text={row.archetype} size={theme.type_scale.body} style={{ fontWeight: 600 }} />
      </div>
      <div
        style={{
          flex: 1,
          height: BAR_HEIGHT_PX,
          background: theme.colors.panel,
          borderRadius: theme.radii.sm,
          overflow: "hidden",
          position: "relative",
        }}
      >
        <div
          style={{
            width: `${(row.share_pct / max) * PERCENT_SCALE * grow}%`,
            height: "100%",
            background: archetypeColor(row.archetype),
            borderRadius: theme.radii.sm,
          }}
        />
      </div>
      <div style={{ width: VALUE_WIDTH_PX, textAlign: "right", fontSize: theme.type_scale.body, fontWeight: 700 }}>
        <CountUp value={row.share_pct} suffix="%" delay={theme.motion.entrance_frames} />
      </div>
      <div style={{ width: VALUE_WIDTH_PX, textAlign: "right" }}>
        <Delta value={row.delta_pct} />
      </div>
      <div style={{ width: RANK_WIDTH_PX, textAlign: "right", color: theme.colors.muted, fontSize: theme.type_scale.label }}>
        {row.previous_rank ? `was #${row.previous_rank}` : ""}
      </div>
    </div>
  );
}

export default function MetaShareBars({ scene }: TemplateProps) {
  const visual = getVisual(scene, "chart");
  const { rows, subtitle } = visualData<{ rows: Row[]; subtitle?: string }>(visual);
  const max = Math.max(1, ...rows.map((row) => row.share_pct));
  const cue = useActiveCue();
  const knownIds = rows.map((row) => row.id ?? row.archetype);

  return (
    <AbsoluteFill style={{ padding: PAGE_PADDING }}>
      <Title title={visual.caption} subtitle={subtitle} />
      <div style={{ display: "flex", flexDirection: "column", gap: 28 }}>
        {rows.map((row, index) => (
          <Bar
            key={row.archetype}
            row={row}
            max={max}
            index={index}
            active={cue?.target ?? null}
            knownIds={knownIds}
          />
        ))}
      </div>
    </AbsoluteFill>
  );
}
