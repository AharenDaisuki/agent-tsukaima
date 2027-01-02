import { getVisual, type TemplateProps, useActiveCue, useEntrance, useTheme, visualData } from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";
import { archetypeColor } from "../_shared/colors";
import { FitText } from "../_shared/FitText";
import { highlightOpacity } from "../_shared/highlight";
import { GRID_COLUMNS, PAGE_PADDING, TOP8_SIZE } from "../_shared/layout";
import { Panel } from "../_shared/Panel";
import { Title } from "../_shared/Title";

const CHAMPION_RANK = 1;

type Row = { id?: string; rank: number; archetype: string; event: string };

function Cell({ row, active, knownIds }: { row: Row; active: string | null; knownIds: string[] }) {
  const theme = useTheme();
  const revealIndex = TOP8_SIZE - row.rank;
  const enter = useEntrance(theme.motion.entrance_frames + revealIndex * theme.motion.stagger_frames);
  const id = row.id ?? row.archetype;
  const champion = row.rank === CHAMPION_RANK;
  return (
    <Panel
      style={{
        opacity: enter * highlightOpacity(active, id, knownIds),
        outline: champion ? `3px solid ${theme.colors.accent}` : undefined,
        minHeight: 220,
      }}
    >
      <div style={{ color: archetypeColor(row.archetype), fontSize: theme.type_scale.heading, fontWeight: 800 }}>
        #{row.rank}
      </div>
      <FitText text={row.archetype} size={theme.type_scale.body} style={{ fontWeight: 700, marginTop: 12 }} />
      <FitText text={row.event} size={theme.type_scale.label} style={{ color: theme.colors.muted, marginTop: 8 }} />
    </Panel>
  );
}

export default function DeckList({ scene }: TemplateProps) {
  const visual = getVisual(scene, "chart");
  const { rows, subtitle } = visualData<{ rows: Row[]; subtitle?: string }>(visual);
  const cue = useActiveCue();
  const knownIds = rows.map((row) => row.id ?? row.archetype);
  return (
    <AbsoluteFill style={{ padding: PAGE_PADDING }}>
      <Title title={visual.caption || "Top 8"} subtitle={subtitle} />
      <div
        style={{
          display: "grid",
          gridTemplateColumns: `repeat(${GRID_COLUMNS}, 1fr)`,
          gap: 24,
        }}
      >
        {rows.map((row) => (
          <Cell
            key={`${row.rank}-${row.archetype}`}
            row={row}
            active={cue?.target ?? null}
            knownIds={knownIds}
          />
        ))}
      </div>
    </AbsoluteFill>
  );
}
