// Public API for scene templates. Import it as "@tsukaima/sdk".
import { type ComponentType, createContext, type CSSProperties, useContext } from "react";
import { spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { Asset, Scene, Theme, Visual } from "./contracts.gen";
import defaultTheme from "../theme.default.json";

export type { Asset, Scene, Theme, Visual };

/** Templates are laid out on this canvas and scaled to the output size. */
export const CANVAS = { width: 1920, height: 1080 } as const;

export type TemplateProps = { scene: Scene; assets: Record<string, Asset> };
export type Template = ComponentType<TemplateProps>;

/**
 * Style for a scene during a transition.
 * `enter` goes from 0 to 1 at the start and `exit` from 1 to 0 at the end.
 */
export type Transition = (progress: { enter: number; exit: number }) => CSSProperties;
export type Transitions = Record<string, Transition>;

export const ThemeContext = createContext<Theme>(defaultTheme as Theme);

export function useTheme(): Theme {
  return useContext(ThemeContext);
}

/** Eased 0..1 entrance progress that starts `delay` frames into the scene. */
export function useEntrance(delay = 0): number {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - delay, fps, config: { damping: 200 } });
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
