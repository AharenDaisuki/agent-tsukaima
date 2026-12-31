import { type TemplateProps, useActiveCue, useTheme } from "@tsukaima/sdk";

export default function Example({ scene }: TemplateProps) {
  const cue = useActiveCue();
  const { colors } = useTheme();
  return (
    <div>
      {scene.visuals[0].caption}
      {cue && (
        <div
          data-cue={cue.target}
          style={{
            marginTop: 24,
            width: 480,
            height: 80,
            background: colors.accent,
          }}
        >
          {cue.target}
        </div>
      )}
    </div>
  );
}
