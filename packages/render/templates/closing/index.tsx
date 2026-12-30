import { getVisual, type TemplateProps, useEntrance, useTheme, visualData } from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";

export default function Closing({ scene }: TemplateProps) {
  const { colors } = useTheme();
  const visual = getVisual(scene, "text");
  const { subtitle } = visualData<{ subtitle?: string }>(visual);
  const enter = useEntrance();
  const late = useEntrance(12);

  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", textAlign: "center" }}>
      <div style={{ fontSize: 110, fontWeight: 700, opacity: enter, transform: `scale(${0.94 + enter * 0.06})` }}>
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
