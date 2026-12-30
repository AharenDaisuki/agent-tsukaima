import { AbsoluteFill, Html5Audio, interpolate, Series, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Asset, RenderProps, Scene } from "./contracts.gen";
import { resolveTemplate, resolveTransition } from "./registry";
import { registry } from "./registry.gen";
import { CANVAS, ThemeContext, useTheme } from "./sdk";
import { sceneFrames } from "./timeline";

const SceneFrame: React.FC<{ topicId: string; scene: Scene; assets: Record<string, Asset> }> = ({
  topicId,
  scene,
  assets,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const theme = useTheme();
  const frames = sceneFrames(scene);
  const Template = resolveTemplate(registry, topicId, scene.template);
  const transition = resolveTransition(registry, topicId, scene.transition);

  // Transitions play inside the scene so that the total length stays fixed.
  const span = Math.min(Math.round((theme.transition_ms / 1000) * fps), Math.floor(frames / 3));
  const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
  const style =
    span > 0
      ? transition({
          enter: interpolate(frame, [0, span], [0, 1], clamp),
          exit: interpolate(frame, [frames - span, frames], [1, 0], clamp),
        })
      : {};
  const { narration } = theme;

  return (
    <AbsoluteFill>
      {scene.audio_path && <Html5Audio src={staticFile(scene.audio_path)} />}
      <AbsoluteFill style={style}>
        <AbsoluteFill style={{ bottom: narration.height, height: "auto" }}>
          <Template scene={scene} assets={assets} />
        </AbsoluteFill>
        {scene.narration && narration.height > 0 && (
          <div
            style={{
              position: "absolute",
              left: 200,
              right: 200,
              bottom: 0,
              height: narration.height,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              paddingBottom: 30,
            }}
          >
            <div
              style={{
                fontSize: narration.font_size,
                lineHeight: 1.35,
                textAlign: "center",
                background: narration.background,
                padding: "14px 36px",
                borderRadius: 12,
              }}
            >
              {scene.narration}
            </div>
          </div>
        )}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const TimelineVideo: React.FC<RenderProps> = ({ timeline, theme }) => {
  const scale = Math.min(timeline.width / CANVAS.width, timeline.height / CANVAS.height);
  return (
    <ThemeContext.Provider value={theme}>
      <AbsoluteFill style={{ background: theme.background, color: theme.colors.text, fontFamily: theme.font_family }}>
        {timeline.audio_path && <Html5Audio src={staticFile(timeline.audio_path)} />}
        <div
          style={{
            position: "absolute",
            width: CANVAS.width,
            height: CANVAS.height,
            left: (timeline.width - CANVAS.width * scale) / 2,
            top: (timeline.height - CANVAS.height * scale) / 2,
            transform: scale === 1 ? undefined : `scale(${scale})`,
            transformOrigin: "top left",
            overflow: "hidden",
          }}
        >
          <Series>
            {timeline.scenes.map((scene) => (
              <Series.Sequence key={scene.id} name={scene.id} durationInFrames={sceneFrames(scene)}>
                <SceneFrame topicId={timeline.topic_id} scene={scene} assets={timeline.assets} />
              </Series.Sequence>
            ))}
          </Series>
        </div>
      </AbsoluteFill>
    </ThemeContext.Provider>
  );
};
