import { Img } from "remotion";

type CardImageProps = {
  src: string;
  width: number;
  height: number;
  opacity?: number;
};

/** Shared card-image frame: contain the full image, with no filters or overlays. */
export function CardImage({ src, width, height, opacity = 1 }: CardImageProps) {
  return (
    <Img
      src={src}
      style={{
        width,
        height,
        flexShrink: 0,
        objectFit: "contain",
        opacity,
      }}
    />
  );
}

export function isCroppedArt(kind: unknown): boolean {
  return kind === "art" || kind === "art_crop";
}
