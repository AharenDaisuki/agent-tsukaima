import type { Template, Transition, Transitions } from "./sdk";

/** `null` marks a declared template that has no component yet. */
type Templates = Record<string, Template | null>;

export type Registry = {
  builtin: Templates;
  topics: Record<string, { templates: Templates; transitions: Transitions }>;
};

const SLIDE_OFFSET_PX = 120;

export const builtinTransitions: Transitions = {
  cut: () => ({}),
  fade: ({ enter, exit }) => ({ opacity: Math.min(enter, exit) }),
  slide: ({ enter, exit }) => ({
    opacity: Math.min(enter, exit),
    transform: `translateX(${(1 - enter) * SLIDE_OFFSET_PX}px)`,
  }),
};

function lookup<T>(table: Record<string, T> | undefined, key: string): T | undefined {
  return table && Object.hasOwn(table, key) ? table[key] : undefined;
}

export function resolveTemplate(registry: Registry, topicId: string, id: string): Template {
  const own = lookup(registry.topics, topicId)?.templates;
  const template = lookup(own, id) !== undefined ? lookup(own, id) : lookup(registry.builtin, id);
  if (!template) throw new Error(`Template ${id} is not available for topic ${topicId}`);
  return template;
}

export function resolveTransition(registry: Registry, topicId: string, id: string): Transition {
  const transition = lookup(lookup(registry.topics, topicId)?.transitions, id) ?? lookup(builtinTransitions, id);
  if (!transition) throw new Error(`Unknown transition ${id} for topic ${topicId}`);
  return transition;
}
