// Public API for scene templates. Import it as "@tsukaima/sdk".
import { type ComponentType, createContext, type CSSProperties, useContext } from "react";
import { spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Asset, Cue, Scene, Theme, Visual } from "./contracts.gen";
import defaultTheme from "../theme.default.json";

export type { Asset, Cue, Scene, Theme, Visual };

/** Templates are laid out on this canvas and scaled to the output size. */
export const CANVAS = { width: 1920, height: 1080 } as const;
export const MS_PER_SEC = 1000;
const ENTRANCE_SPRING_DAMPING = 200;

export type TemplateProps = { scene: Scene; assets: Record<string, Asset> };
export type Template = ComponentType<TemplateProps>;

/**
 * Style for a scene during a transition.
 * `enter` goes from 0 to 1 at the start and `exit` from 1 to 0 at the end.
 */
export type Transition = (progress: { enter: number; exit: number }) => CSSProperties;
export type Transitions = Record<string, Transition>;

export const ThemeContext = createContext<Theme>(defaultTheme as Theme);
export const SceneContext = createContext<Scene | null>(null);

export function useTheme(): Theme {
  return useContext(ThemeContext);
}

function useScene(): Scene {
  const scene = useContext(SceneContext);
  if (!scene) throw new Error("useCue needs a scene context");
  return scene;
}

function cueTime(scene: Scene, cue: Cue): number {
  if (cue.at_ms !== null && cue.at_ms !== undefined) return cue.at_ms;
  const length = Math.max(scene.narration.length, 1);
  return Math.round((cue.char_offset / length) * (scene.duration_ms ?? 0));
}

/** Progress from 0 to 1 since the latest cue at or before the current time. */
export function useCue(): { progress: number; cue: Cue | null } {
  const scene = useScene();
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (scene.cues.length === 0) return { progress: 0, cue: null };
  const now = (frame / fps) * MS_PER_SEC;
  let active: Cue | null = null;
  let started = 0;
  for (const cue of scene.cues) {
    const at = cueTime(scene, cue);
    if (at <= now) {
      active = cue;
      started = at;
    } else {
      break;
    }
  }
  if (!active) return { progress: 0, cue: null };
  const span = Math.max((scene.duration_ms ?? started + 1) - started, 1);
  return { progress: Math.min(1, (now - started) / span), cue: active };
}

/** The latest cue whose time has been reached, or null when the scene has none. */
export function useActiveCue(): Cue | null {
  return useCue().cue;
}

/** Eased 0..1 entrance progress that starts `delay` frames into the scene. */
export function useEntrance(delay = 0): number {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - delay, fps, config: { damping: ENTRANCE_SPRING_DAMPING } });
}

export function findVisual(scene: Scene, kind: string): Visual | undefined {
  return scene.visuals.find((v) => v.kind === kind);
}

export function getVisual(scene: Scene, kind: string): Visual {
  const visual = findVisual(scene, kind);
  if (!visual) throw new Error(`Scene ${scene.id} needs a ${kind} visual for ${scene.template}`);
  return visual;
}

export function findRole(scene: Scene, role: string): Visual | undefined {
  return scene.visuals.find((v) => v.role === role);
}

export function getRole(scene: Scene, role: string): Visual {
  const visual = findRole(scene, role);
  if (!visual) throw new Error(`Scene ${scene.id} needs a visual with role ${role} for ${scene.template}`);
  return visual;
}

export function findRoles(scene: Scene, role: string): Visual[] {
  return scene.visuals.filter((v) => v.role === role);
}

export function getRoles(scene: Scene, role: string): Visual[] {
  const visuals = findRoles(scene, role);
  if (visuals.length === 0) {
    throw new Error(`Scene ${scene.id} needs visuals with role ${role} for ${scene.template}`);
  }
  return visuals;
}

export function visualData<T>(visual: Visual): T {
  return visual.data as T;
}

export function getAsset(assets: Record<string, Asset>, visual: Visual): Asset {
  const asset = visual.asset_id ? assets[visual.asset_id] : undefined;
  if (!asset) throw new Error(`Missing asset for ${visual.kind} visual`);
  return asset;
}

export function assetUrl(asset: Asset): string {
  return staticFile(asset.path);
}
