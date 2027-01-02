import { loadFont as loadBodyFont } from "@remotion/google-fonts/SourceSans3";
import { loadFont as loadTitleFont } from "@remotion/google-fonts/SourceSerif4";
import { AbsoluteFill, Html5Audio, interpolate, Sequence, Series, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Asset, RenderProps, Scene } from "./contracts.gen";
import { resolveTemplate, resolveTransition } from "./registry";
import { registry } from "./registry.gen";
import { CANVAS, MS_PER_SEC, SceneContext, ThemeContext, useTheme } from "./sdk";
import { sceneFrames } from "./timeline";

const TRANSITION_MAX_SCENE_DIVISOR = 3;
const BODY_FONT_WEIGHTS: Array<"400" | "600" | "700"> = ["400", "600", "700"];
const TITLE_FONT_WEIGHTS: Array<"600" | "700"> = ["600", "700"];
const FONT_SUBSETS: Array<"latin"> = ["latin"];

loadBodyFont("normal", { weights: [...BODY_FONT_WEIGHTS], subsets: [...FONT_SUBSETS] });
loadTitleFont("normal", { weights: [...TITLE_FONT_WEIGHTS], subsets: [...FONT_SUBSETS] });

function captionAt(scene: Scene, nowMs: number): string {
  if (scene.subtitles.length > 0) {
    const hit = scene.subtitles.find((item) => nowMs >= item.start_ms && nowMs < item.end_ms);
    return hit?.text ?? "";
  }
  return scene.narration;
}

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
  const span = Math.min(
    Math.round((theme.transition_ms / MS_PER_SEC) * fps),
    Math.floor(frames / TRANSITION_MAX_SCENE_DIVISOR),
  );
  const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
  const style =
    span > 0
      ? transition({
          enter: interpolate(frame, [0, span], [0, 1], clamp),
          exit: interpolate(frame, [frames - span, frames], [1, 0], clamp),
        })
      : {};
  const { narration } = theme;
  const caption = captionAt(scene, (frame / fps) * MS_PER_SEC);
  const audioFrom = Math.round((scene.audio_offset_ms / MS_PER_SEC) * fps);

  return (
    <AbsoluteFill>
      {scene.audio_path && (
        <Sequence from={audioFrom}>
          <Html5Audio src={staticFile(scene.audio_path)} />
        </Sequence>
      )}
      <AbsoluteFill style={style}>
        <AbsoluteFill style={{ bottom: narration.height, height: "auto" }}>
          <SceneContext.Provider value={scene}>
            <Template scene={scene} assets={assets} />
          </SceneContext.Provider>
        </AbsoluteFill>
        {caption && narration.height > 0 && (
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
                whiteSpace: "pre-line",
                maxWidth: "100%",
              }}
            >
              {caption}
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
