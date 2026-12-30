import type { Scene, Timeline } from "./contracts.gen";

export function sceneFrames(scene: Scene): number {
  if (!scene.duration_frames || scene.duration_frames <= 0) {
    throw new Error(`Scene ${scene.id} has no duration_frames`);
  }
  return scene.duration_frames;
}

export function totalFrames(timeline: Timeline): number {
  return timeline.scenes.reduce((sum, scene) => sum + sceneFrames(scene), 0);
}
