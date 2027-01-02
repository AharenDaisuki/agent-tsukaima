import {
  assetUrl,
  getAsset,
  getRoles,
  getVisual,
  type TemplateProps,
  useActiveCue,
  useEntrance,
  useTheme,
  visualData,
} from "@tsukaima/sdk";
import { AbsoluteFill } from "remotion";
import { CardImage } from "../_shared/CardImage";
import { FitText } from "../_shared/FitText";
import { highlightOpacity } from "../_shared/highlight";
import { PAGE_PADDING } from "../_shared/layout";
import { Title } from "../_shared/Title";

const CARD_WIDTH_PX = 280;
const CARD_HEIGHT_PX = 390;

type SpotlightData = { id?: string; heading?: string; finish: string; summary: string };

export default function DeckSpotlight({ scene, assets }: TemplateProps) {
  const theme = useTheme();
  const visual = getVisual(scene, "chart");
  const data = visualData<SpotlightData>(visual);
  const cards = getRoles(scene, "card");
  const enter = useEntrance();
  const cue = useActiveCue();
  const id = data.id ?? visual.caption;

  return (
    <AbsoluteFill style={{ padding: PAGE_PADDING, opacity: highlightOpacity(cue?.target, id, [id]) }}>
      <Title title={visual.caption} subtitle={data.heading} />
      <div style={{ fontSize: theme.type_scale.heading, color: theme.colors.accent, marginBottom: 16 }}>{data.finish}</div>
      <div style={{ fontSize: theme.type_scale.body, maxWidth: 1400, marginBottom: 32 }}>{data.summary}</div>
      <div style={{ display: "flex", gap: 32, opacity: enter }}>
        {cards.map((card) => (
          <div key={card.caption} style={{ textAlign: "center" }}>
            <CardImage src={assetUrl(getAsset(assets, card))} width={CARD_WIDTH_PX} height={CARD_HEIGHT_PX} />
            <FitText text={card.caption} size={theme.type_scale.label} style={{ marginTop: 12 }} />
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
}
