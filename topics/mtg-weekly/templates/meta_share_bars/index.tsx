import { getVisual, type TemplateProps, useEntrance, useTheme, visualData } from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";
import { Delta } from "../_shared/Delta";

const BAR_ENTRANCE_DELAY_FRAMES = 8;
const BAR_ENTRANCE_STAGGER_FRAMES = 5;
const PERCENT_SCALE = 100;
const PCT_DISPLAY_DECIMALS = 1;

type Row = { archetype: string; share_pct: number; delta_pct: number };

function Bar({ row, max, index }: { row: Row; max: number; index: number }) {
  const { colors } = useTheme();
  const grow = useEntrance(BAR_ENTRANCE_DELAY_FRAMES + index * BAR_ENTRANCE_STAGGER_FRAMES);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 32, opacity: grow }}>
      <div style={{ width: 460, fontSize: 38, fontWeight: 600 }}>{row.archetype}</div>
      <div style={{ flex: 1, height: 52, background: colors.panel, borderRadius: 8, overflow: "hidden" }}>
        <div
          style={{
            width: `${(row.share_pct / max) * PERCENT_SCALE * grow}%`,
            height: "100%",
            background: index === 0 ? colors.accent : colors.secondary,
            borderRadius: 8,
          }}
        />
      </div>
      <div style={{ width: 150, textAlign: "right", fontSize: 40, fontWeight: 700, fontVariantNumeric: "tabular-nums" }}>
        {(row.share_pct * grow).toFixed(PCT_DISPLAY_DECIMALS)}%
      </div>
      <div style={{ width: 150, textAlign: "right" }}>
        <Delta value={row.delta_pct} />
      </div>
    </div>
  );
}

export default function MetaShareBars({ scene }: TemplateProps) {
  const { colors } = useTheme();
  const visual = getVisual(scene, "chart");
  const { rows, subtitle } = visualData<{ rows: Row[]; subtitle?: string }>(visual);
  const max = Math.max(1, ...rows.map((r) => r.share_pct));

  return (
    <AbsoluteFill style={{ padding: "80px 140px 0" }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 32, marginBottom: 56 }}>
        <div style={{ fontSize: 72, fontWeight: 800 }}>{visual.caption}</div>
        {subtitle && <div style={{ fontSize: 36, color: colors.muted }}>{subtitle}</div>}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 40 }}>
        {rows.map((row, i) => (
          <Bar key={row.archetype} row={row} max={max} index={i} />
        ))}
      </div>
    </AbsoluteFill>
  );
}
