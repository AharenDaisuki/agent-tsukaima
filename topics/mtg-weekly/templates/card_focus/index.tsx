import { assetUrl, getAsset, getVisual, type TemplateProps, useEntrance, useTheme, visualData } from "@tsukaima/sdk";
import type { ReactNode } from "react";
import { AbsoluteFill } from "remotion";
import { CardImage, isCroppedArt } from "../_shared/CardImage";
import { Delta } from "../_shared/Delta";

const LATE_ENTRANCE_DELAY_FRAMES = 10;
const TEXT_SLIDE_PX = 40;
const PCT_DISPLAY_DECIMALS = 1;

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
  const asset = getAsset(assets, visual);
  const data = visualData<CardData>(visual);
  const enter = useEntrance();
  const late = useEntrance(LATE_ENTRANCE_DELAY_FRAMES);
  const cropped = isCroppedArt(asset.metadata?.image_kind);

  return (
    <AbsoluteFill style={{ flexDirection: "row", alignItems: "center", padding: "60px 160px 20px", gap: 100 }}>
      <CardImage src={assetUrl(asset)} width={560} height={780} opacity={enter} />
      <div style={{ flex: 1, opacity: late, transform: `translateX(${(1 - late) * TEXT_SLIDE_PX}px)` }}>
        {data.heading && (
          <div style={{ fontSize: 32, letterSpacing: 6, textTransform: "uppercase", color: colors.accent }}>
            {data.heading}
          </div>
        )}
        <div style={{ fontSize: 84, fontWeight: 800, lineHeight: 1.1, margin: "16px 0" }}>{visual.caption}</div>
        {data.archetype && <div style={{ fontSize: 40, color: colors.muted }}>{data.archetype}</div>}
        {data.summary && <div style={{ fontSize: 40, lineHeight: 1.4, marginTop: 40 }}>{data.summary}</div>}
        <div style={{ display: "flex", gap: 32, marginTop: 48 }}>
          {data.play_rate_pct !== undefined && (
            <Stat label="Play rate">{data.play_rate_pct.toFixed(PCT_DISPLAY_DECIMALS)}%</Stat>
          )}
          {data.delta_pct !== undefined && (
            <Stat label="Weekly change">
              <Delta value={data.delta_pct} size={64} />
            </Stat>
          )}
        </div>
        {visual.credit && <div style={{ fontSize: 26, color: colors.muted, marginTop: 32 }}>Art: {visual.credit}</div>}
        {cropped && asset.license && (
          <div style={{ fontSize: 22, color: colors.muted, marginTop: 12 }}>{asset.license}</div>
        )}
      </div>
    </AbsoluteFill>
  );
}
