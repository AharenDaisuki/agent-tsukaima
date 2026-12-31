import { assetUrl, getAsset, getRole, type TemplateProps } from "@tsukaima/sdk";
import { AbsoluteFill, Img } from "remotion";

export default function Example({ scene, assets }: TemplateProps) {
  const left = getRole(scene, "left");
  const right = getRole(scene, "right");
  return (
    <AbsoluteFill style={{ flexDirection: "row", justifyContent: "center", alignItems: "center", gap: 40 }}>
      <Img src={assetUrl(getAsset(assets, left))} style={{ width: 180, height: 180, objectFit: "contain" }} />
      <Img src={assetUrl(getAsset(assets, right))} style={{ width: 180, height: 180, objectFit: "contain" }} />
    </AbsoluteFill>
  );
}
