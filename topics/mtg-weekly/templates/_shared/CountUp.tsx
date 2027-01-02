import { useEntrance } from "@tsukaima/sdk";

const PCT_DISPLAY_DECIMALS = 1;

type CountUpProps = {
  value: number;
  suffix?: string;
  delay?: number;
};

export function CountUp({ value, suffix = "", delay = 0 }: CountUpProps) {
  const progress = useEntrance(delay);
  return (
    <span style={{ fontVariantNumeric: "tabular-nums" }}>
      {(value * progress).toFixed(PCT_DISPLAY_DECIMALS)}
      {suffix}
    </span>
  );
}
