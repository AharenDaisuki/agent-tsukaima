import { getVisual, type TemplateProps, useActiveCue, useTheme, visualData } from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";
import { FitText } from "../_shared/FitText";
import { highlightOpacity } from "../_shared/highlight";
import { PAGE_PADDING } from "../_shared/layout";
import { Panel } from "../_shared/Panel";
import { Title } from "../_shared/Title";

const SUMMARY_MAX_WIDTH_PX = 1500;
const SUMMARY_LINE_HEIGHT = 1.35;

type Split = { card: string; effect_pct: number; total_matches?: number };
type Impact = { name: string; impact_score: number; lower?: number; upper?: number };
type SignalData = {
  id?: string;
  summary: string;
  insufficient?: boolean;
  note?: string;
  splitter: Split[];
  impact: Impact[];
};

export default function IterationSignals({ scene }: TemplateProps) {
  const theme = useTheme();
  const visual = getVisual(scene, "chart");
  const data = visualData<SignalData>(visual);
  const cue = useActiveCue();
  const id = data.id ?? visual.caption;
  const empty = data.insufficient || (data.splitter.length === 0 && data.impact.length === 0);

  return (
    <AbsoluteFill style={{ padding: PAGE_PADDING, opacity: highlightOpacity(cue?.target, id, [id]) }}>
      <Title title={visual.caption} subtitle="Online-event signals, not a conclusion" />
      <div
        style={{
          fontSize: theme.type_scale.body,
          marginBottom: 32,
          maxWidth: SUMMARY_MAX_WIDTH_PX,
          lineHeight: SUMMARY_LINE_HEIGHT,
          overflowWrap: "anywhere",
        }}
      >
        {data.summary}
      </div>
      {empty ? (
        <Panel>
          <div style={{ fontSize: theme.type_scale.heading }}>Not enough matches to judge this split.</div>
          {data.note && <div style={{ marginTop: 16, color: theme.colors.muted }}>{data.note}</div>}
        </Panel>
      ) : (
        <div style={{ display: "flex", gap: 40 }}>
          <Panel style={{ flex: 1 }}>
            <div style={{ fontSize: theme.type_scale.heading, marginBottom: 20 }}>Winrate Splitter</div>
            {data.splitter.map((row) => (
              <div key={row.card} style={{ display: "flex", justifyContent: "space-between", marginBottom: 16 }}>
                <FitText text={row.card} size={theme.type_scale.body} />
                <div style={{ fontVariantNumeric: "tabular-nums" }}>{row.effect_pct.toFixed(1)} pp</div>
              </div>
            ))}
          </Panel>
          <Panel style={{ flex: 1 }}>
            <div style={{ fontSize: theme.type_scale.heading, marginBottom: 20 }}>Card Impact</div>
            {data.impact.map((row) => (
              <div key={row.name} style={{ display: "flex", justifyContent: "space-between", marginBottom: 16 }}>
                <FitText text={row.name} size={theme.type_scale.body} />
                <div style={{ fontVariantNumeric: "tabular-nums" }}>{row.impact_score}</div>
              </div>
            ))}
          </Panel>
        </div>
      )}
      {data.note && !empty && (
        <div style={{ marginTop: 28, color: theme.colors.muted, fontSize: theme.type_scale.label }}>{data.note}</div>
      )}
    </AbsoluteFill>
  );
}
