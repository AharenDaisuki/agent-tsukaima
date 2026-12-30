import { type TemplateProps } from "@tsukaima/sdk";

export default function Example({ scene }: TemplateProps) {
  return <div>{scene.visuals[0].caption}</div>;
}
