import { type CalculateMetadataFunction, Composition } from "remotion";
import sample from "../sample/timeline.json";
import defaultTheme from "../theme.default.json";
import type { RenderProps, Theme, Timeline } from "./contracts.gen";
import { totalFrames } from "./timeline";
import { TimelineVideo } from "./TimelineVideo";

const defaultProps: RenderProps = { timeline: sample as Timeline, theme: defaultTheme as Theme };

const calculateMetadata: CalculateMetadataFunction<RenderProps> = ({ props: { timeline } }) => ({
  durationInFrames: totalFrames(timeline),
  fps: timeline.fps,
  width: timeline.width,
  height: timeline.height,
});

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="Timeline"
      component={TimelineVideo}
      defaultProps={defaultProps}
      calculateMetadata={calculateMetadata}
      durationInFrames={totalFrames(defaultProps.timeline)}
      fps={defaultProps.timeline.fps}
      width={defaultProps.timeline.width}
      height={defaultProps.timeline.height}
    />
  );
};
