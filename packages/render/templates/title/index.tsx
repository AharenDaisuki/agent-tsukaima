import { getVisual, type TemplateProps, useEntrance, useTheme, visualData } from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";

const LATE_ENTRANCE_DELAY_FRAMES = 10;
const TITLE_RISE_PX = 40;

export default function Title({ scene }: TemplateProps) {
  const { colors } = useTheme();
  const visual = getVisual(scene, "text");
  const { subtitle, tagline } = visualData<{ subtitle?: string; tagline?: string }>(visual);
  const enter = useEntrance();
  const late = useEntrance(LATE_ENTRANCE_DELAY_FRAMES);

  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", textAlign: "center" }}>
      {tagline && (
        <div style={{ fontSize: 34, letterSpacing: 8, textTransform: "uppercase", color: colors.accent, opacity: late }}>
          {tagline}
        </div>
      )}
      <div
        style={{
          fontSize: 150,
          fontWeight: 800,
          margin: "16px 0",
          opacity: enter,
          transform: `translateY(${(1 - enter) * TITLE_RISE_PX}px)`,
        }}
      >
        {visual.caption}
      </div>
      <div style={{ width: 360 * late, height: 6, background: colors.accent, borderRadius: 3 }} />
      {subtitle && <div style={{ fontSize: 52, marginTop: 36, color: colors.muted, opacity: late }}>{subtitle}</div>}
    </AbsoluteFill>
  );
}
