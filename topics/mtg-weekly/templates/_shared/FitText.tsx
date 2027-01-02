import type { CSSProperties } from "react";

const MIN_FIT_RATIO = 0.55;
const LONG_TEXT_CHARS = 22;

type FitTextProps = {
  text: string;
  size: number;
  style?: CSSProperties;
};

/** Shrink long names so they stay inside the 1920x1080 layout. */
export function FitText({ text, size, style }: FitTextProps) {
  const scale = text.length <= LONG_TEXT_CHARS ? 1 : Math.max(MIN_FIT_RATIO, LONG_TEXT_CHARS / text.length);
  return (
    <div
      style={{
        fontSize: Math.round(size * scale),
        lineHeight: 1.15,
        overflowWrap: "anywhere",
        ...style,
      }}
    >
      {text}
    </div>
  );
}
