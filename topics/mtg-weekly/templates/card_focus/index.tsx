import {
  assetUrl,
  getAsset,
  getVisual,
  type TemplateProps,
  useActiveCue,
  useEntrance,
  useTheme,
  visualData,
} from "@tsukaima/sdk";
import type { ReactNode } from "react";
import { AbsoluteFill } from "remotion";
import { CardImage, isCroppedArt } from "../_shared/CardImage";
import { Delta } from "../_shared/Delta";
import { FitText } from "../_shared/FitText";
import { highlightOpacity } from "../_shared/highlight";
import { Panel } from "../_shared/Panel";

const LATE_ENTRANCE_DELAY_FRAMES = 10;
const TEXT_SLIDE_PX = 40;
const PCT_DISPLAY_DECIMALS = 1;
const CARD_WIDTH_PX = 560;
const CARD_HEIGHT_PX = 780;

type CardData = {
  id?: string;
  heading?: string;
  archetype?: string;
  play_rate_pct?: number;
  delta_pct?: number;
  summary?: string;
  keywords?: string[];
};

function Stat({ label, children }: { label: string; children: ReactNode }) {
  const { colors, type_scale: typeScale } = useTheme();
  return (
    <Panel style={{ minWidth: 300 }}>
      <div style={{ fontSize: typeScale.label, color: colors.muted, marginBottom: 12 }}>{label}</div>
      <div style={{ fontSize: 64, fontWeight: 700, lineHeight: 1.1 }}>{children}</div>
    </Panel>
  );
}

export default function CardFocus({ scene, assets }: TemplateProps) {
  const theme = useTheme();
  const visual = getVisual(scene, "image");
  const asset = getAsset(assets, visual);
  const data = visualData<CardData>(visual);
  const enter = useEntrance();
  const late = useEntrance(LATE_ENTRANCE_DELAY_FRAMES);
  const cropped = isCroppedArt(asset.metadata?.image_kind);
  const cue = useActiveCue();
  const target = data.id ?? visual.caption;
  const opacity = highlightOpacity(cue?.target, target, [target]);

  return (
    <AbsoluteFill
      style={{
        flexDirection: "row",
        alignItems: "center",
        padding: "60px 160px 20px",
        gap: 100,
        opacity,
      }}
    >
      <CardImage src={assetUrl(asset)} width={CARD_WIDTH_PX} height={CARD_HEIGHT_PX} opacity={enter} />
      <div style={{ flex: 1, opacity: late, transform: `translateX(${(1 - late) * TEXT_SLIDE_PX}px)` }}>
        {data.heading && (
          <div
            style={{
              fontSize: theme.type_scale.label,
              letterSpacing: 6,
              textTransform: "uppercase",
              color: theme.colors.accent,
            }}
          >
            {data.heading}
          </div>
        )}
        <FitText
          text={visual.caption}
          size={84}
          style={{ fontWeight: 800, margin: "16px 0", fontFamily: theme.title_font_family ?? theme.font_family }}
        />
        {data.archetype && (
          <FitText text={data.archetype} size={theme.type_scale.body} style={{ color: theme.colors.muted }} />
        )}
        {data.keywords && data.keywords.length > 0 ? (
          <div style={{ display: "flex", gap: 16, marginTop: 40, flexWrap: "wrap" }}>
            {data.keywords.map((word) => (
              <Panel key={word}>
                <div style={{ fontSize: theme.type_scale.body }}>{word}</div>
              </Panel>
            ))}
          </div>
        ) : (
          data.summary && <div style={{ fontSize: theme.type_scale.body, lineHeight: 1.4, marginTop: 40 }}>{data.summary}</div>
        )}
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
        {visual.credit && (
          <div style={{ fontSize: 26, color: theme.colors.muted, marginTop: 32 }}>Art: {visual.credit}</div>
        )}
        {cropped && asset.license && (
          <div style={{ fontSize: 22, color: theme.colors.muted, marginTop: 12 }}>{asset.license}</div>
        )}
      </div>
    </AbsoluteFill>
  );
}
