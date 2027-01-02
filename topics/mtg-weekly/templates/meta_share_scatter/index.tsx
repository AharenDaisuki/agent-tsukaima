import { getVisual, type TemplateProps, useActiveCue, useEntrance, useTheme, visualData } from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";
import { archetypeColor } from "../_shared/colors";
import { FitText } from "../_shared/FitText";
import { highlightOpacity } from "../_shared/highlight";
import { MIDLINE_PCT, PAGE_PADDING } from "../_shared/layout";
import {
  AXIS_PAD_PCT,
  connector,
  LABEL_WIDTH_PX,
  midlineLabelRect,
  PLOT_HEIGHT_PX,
  PLOT_LEFT_PX,
  PLOT_TOP_PX,
  PLOT_WIDTH_PX,
  placeScatterPoints,
  type ScatterPoint,
} from "../_shared/scatterLayout";
import { Title } from "../_shared/Title";

const CONNECTOR_STROKE_PX = 1.5;
const AXIS_LABEL_GAP_PX = 16;
const PLOT_BLOCK_EXTRA_PX = 80;
const Y_AXIS_LABEL_LEFT_PX = 0;
const STATS_FONT_PX = 20;

function scale(value: number, min: number, max: number, size: number): number {
  const span = Math.max(max - min, 1);
  return ((value - min) / span) * size;
}

export default function MetaShareScatter({ scene }: TemplateProps) {
  const theme = useTheme();
  const visual = getVisual(scene, "chart");
  const { points, subtitle } = visualData<{ points: ScatterPoint[]; subtitle?: string }>(visual);
  const cue = useActiveCue();
  const knownIds = points.map((point) => point.id ?? point.archetype);
  const enter = useEntrance();
  const maxShare = Math.max(...points.map((point) => point.share_pct), AXIS_PAD_PCT);
  const minWin = Math.min(...points.map((point) => point.win_rate_pct), MIDLINE_PCT) - AXIS_PAD_PCT;
  const maxWin = Math.max(...points.map((point) => point.win_rate_pct), MIDLINE_PCT) + AXIS_PAD_PCT;
  const midY = PLOT_TOP_PX + PLOT_HEIGHT_PX - scale(MIDLINE_PCT, minWin, maxWin, PLOT_HEIGHT_PX);
  const placed = placeScatterPoints(points, minWin, maxWin, maxShare, midY);
  const midlineLabel = midlineLabelRect(midY);

  return (
    <AbsoluteFill style={{ padding: PAGE_PADDING }}>
      <Title title={visual.caption || "Share vs win rate"} subtitle={subtitle} />
      <div style={{ position: "relative", height: PLOT_HEIGHT_PX + PLOT_BLOCK_EXTRA_PX, opacity: enter }}>
        <div
          style={{
            position: "absolute",
            left: PLOT_LEFT_PX,
            top: PLOT_TOP_PX,
            width: PLOT_WIDTH_PX,
            height: PLOT_HEIGHT_PX,
            borderLeft: `2px solid ${theme.colors.muted}`,
            borderBottom: `2px solid ${theme.colors.muted}`,
          }}
        />
        <div
          style={{
            position: "absolute",
            left: PLOT_LEFT_PX,
            top: midY,
            width: PLOT_WIDTH_PX,
            borderTop: `2px dashed ${theme.colors.accent}`,
          }}
        />
        <div
          style={{
            position: "absolute",
            left: midlineLabel.left,
            top: midlineLabel.top,
            width: midlineLabel.width,
            color: theme.colors.accent,
            fontSize: theme.type_scale.label,
            textAlign: "right",
          }}
        >
          50% win rate
        </div>
        <svg
          width="100%"
          height="100%"
          style={{ position: "absolute", left: 0, top: 0, pointerEvents: "none", overflow: "visible" }}
        >
          {placed.map((item) => {
            const line = connector(item.x, item.y, item.size, item.label);
            if (!line) return null;
            return (
              <line
                key={`${item.id}-link`}
                x1={line.x1}
                y1={line.y1}
                x2={line.x2}
                y2={line.y2}
                stroke={theme.colors.muted}
                strokeWidth={CONNECTOR_STROKE_PX}
                opacity={highlightOpacity(cue?.target, item.id, knownIds)}
              />
            );
          })}
        </svg>
        {placed.map((item) => {
          const opacity = highlightOpacity(cue?.target, item.id, knownIds);
          return (
            <div key={item.id} style={{ opacity }}>
              <div
                style={{
                  position: "absolute",
                  left: item.bubble.left,
                  top: item.bubble.top,
                  width: item.size,
                  height: item.size,
                  borderRadius: item.size,
                  background: archetypeColor(item.point.archetype),
                }}
              />
              <div style={{ position: "absolute", left: item.label.left, top: item.label.top, width: LABEL_WIDTH_PX }}>
                <FitText text={item.point.archetype} size={theme.type_scale.label} />
                <div style={{ color: theme.colors.muted, fontSize: STATS_FONT_PX }}>
                  {item.point.share_pct.toFixed(1)}% · {item.point.win_rate_pct.toFixed(1)}%
                </div>
              </div>
            </div>
          );
        })}
        <div
          style={{
            position: "absolute",
            left: PLOT_LEFT_PX,
            top: PLOT_TOP_PX + PLOT_HEIGHT_PX + AXIS_LABEL_GAP_PX,
            color: theme.colors.muted,
          }}
        >
          Metagame Share (%)
        </div>
        <div
          style={{
            position: "absolute",
            left: Y_AXIS_LABEL_LEFT_PX,
            top: PLOT_TOP_PX + PLOT_HEIGHT_PX / 2,
            transform: "rotate(-90deg)",
            color: theme.colors.muted,
          }}
        >
          Win Rate (%)
        </div>
      </div>
    </AbsoluteFill>
  );
}
