import { useTheme } from "@tsukaima/sdk";
import { FitText } from "./FitText";

type TitleProps = {
  title: string;
  subtitle?: string;
};

export function Title({ title, subtitle }: TitleProps) {
  const theme = useTheme();
  return (
    <div style={{ display: "flex", alignItems: "baseline", gap: theme.spacing.md, marginBottom: theme.spacing.lg }}>
      <FitText
        text={title}
        size={theme.type_scale.title}
        style={{ fontWeight: 800, fontFamily: theme.title_font_family ?? theme.font_family }}
      />
      {subtitle && (
        <div style={{ fontSize: theme.type_scale.body, color: theme.colors.muted }}>{subtitle}</div>
      )}
    </div>
  );
}
