import { assetUrl, getAsset, getVisual, type TemplateProps, useEntrance, useTheme, visualData } from "@tsukaima/sdk";
import type { ReactNode } from "react";
import { AbsoluteFill, Img } from "remotion";
import { Delta } from "../_shared/Delta";

type CardData = {
  heading?: string;
  archetype?: string;
  play_rate_pct?: number;
  delta_pct?: number;
  summary?: string;
};

function Stat({ label, children }: { label: string; children: ReactNode }) {
  const { colors } = useTheme();
  return (
    <div style={{ background: colors.panel, borderRadius: 16, padding: "28px 40px", minWidth: 300 }}>
      <div style={{ fontSize: 28, color: colors.muted, marginBottom: 12 }}>{label}</div>
      <div style={{ fontSize: 64, fontWeight: 700, lineHeight: 1.1 }}>{children}</div>
    </div>
  );
}

export default function CardFocus({ scene, assets }: TemplateProps) {
  const { colors } = useTheme();
  const visual = getVisual(scene, "image");
  const data = visualData<CardData>(visual);
  const enter = useEntrance();
  const late = useEntrance(10);

  return (
    <AbsoluteFill style={{ flexDirection: "row", alignItems: "center", padding: "60px 160px 20px", gap: 100 }}>
      <Img
        src={assetUrl(getAsset(assets, visual))}
        style={{
          width: 560,
          height: 780,
          flexShrink: 0,
          objectFit: "contain",
          opacity: enter,
          transform: `scale(${0.92 + enter * 0.08})`,
          filter: "drop-shadow(0 24px 40px rgba(0,0,0,0.6))",
        }}
      />
      <div style={{ flex: 1, opacity: late, transform: `translateX(${(1 - late) * 40}px)` }}>
        {data.heading && (
          <div style={{ fontSize: 32, letterSpacing: 6, textTransform: "uppercase", color: colors.accent }}>
            {data.heading}
          </div>
        )}
        <div style={{ fontSize: 84, fontWeight: 800, lineHeight: 1.1, margin: "16px 0" }}>{visual.caption}</div>
        {data.archetype && <div style={{ fontSize: 40, color: colors.muted }}>{data.archetype}</div>}
        {data.summary && <div style={{ fontSize: 40, lineHeight: 1.4, marginTop: 40 }}>{data.summary}</div>}
        <div style={{ display: "flex", gap: 32, marginTop: 48 }}>
          {data.play_rate_pct !== undefined && <Stat label="Play rate">{data.play_rate_pct.toFixed(1)}%</Stat>}
          {data.delta_pct !== undefined && (
            <Stat label="Weekly change">
              <Delta value={data.delta_pct} size={64} />
            </Stat>
          )}
        </div>
        {visual.credit && <div style={{ fontSize: 26, color: colors.muted, marginTop: 32 }}>Art: {visual.credit}</div>}
      </div>
    </AbsoluteFill>
  );
}
