import { useTheme } from "@tsukaima/sdk";

const PCT_DISPLAY_DECIMALS = 1;
const DEFAULT_DELTA_SIZE_PX = 34;

export function Delta({ value, size = DEFAULT_DELTA_SIZE_PX }: { value: number; size?: number }) {
  const { colors } = useTheme();
  const color = value > 0 ? colors.positive : value < 0 ? colors.negative : colors.muted;
  const arrow = value > 0 ? "▲" : value < 0 ? "▼" : "–";
  return (
    <span style={{ color, fontSize: size, fontWeight: 600, fontVariantNumeric: "tabular-nums" }}>
      {arrow} {Math.abs(value).toFixed(PCT_DISPLAY_DECIMALS)} pp
    </span>
  );
}
