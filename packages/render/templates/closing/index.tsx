import { getVisual, type TemplateProps, useEntrance, useTheme, visualData } from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";

const SUBTITLE_ENTRANCE_DELAY_FRAMES = 12;
const CLOSING_ENTER_SCALE_FROM = 0.94;
const CLOSING_ENTER_SCALE_DELTA = 0.06;

export default function Closing({ scene }: TemplateProps) {
  const { colors } = useTheme();
  const visual = getVisual(scene, "text");
  const { subtitle } = visualData<{ subtitle?: string }>(visual);
  const enter = useEntrance();
  const late = useEntrance(SUBTITLE_ENTRANCE_DELAY_FRAMES);

  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", textAlign: "center" }}>
      <div style={{ fontSize: 110, fontWeight: 700, opacity: enter, transform: `scale(${CLOSING_ENTER_SCALE_FROM + enter * CLOSING_ENTER_SCALE_DELTA})` }}>
        {visual.caption}
      </div>
      {subtitle && (
        <div style={{ fontSize: 48, marginTop: 32, color: colors.accent, letterSpacing: 4, opacity: late }}>
          {subtitle}
        </div>
      )}
    </AbsoluteFill>
  );
}
