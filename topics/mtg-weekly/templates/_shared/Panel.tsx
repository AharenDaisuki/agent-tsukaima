import { useTheme } from "@tsukaima/sdk";
import type { CSSProperties, ReactNode } from "react";

type PanelProps = {
  children: ReactNode;
  style?: CSSProperties;
};

export function Panel({ children, style }: PanelProps) {
  const theme = useTheme();
  return (
    <div
      style={{
        background: theme.colors.panel,
        borderRadius: theme.radii.md,
        padding: `${theme.spacing.sm}px ${theme.spacing.md}px`,
        ...style,
      }}
    >
      {children}
    </div>
  );
}
