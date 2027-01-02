export const PLOT_LEFT_PX = 120;
export const PLOT_TOP_PX = 40;
export const PLOT_WIDTH_PX = 1500;
export const PLOT_HEIGHT_PX = 620;
export const MIN_BUBBLE_PX = 18;
export const MAX_BUBBLE_PX = 54;
export const AXIS_PAD_PCT = 4;
export const LABEL_WIDTH_PX = 200;
export const LABEL_GAP_PX = 10;
export const LABEL_PAD_PX = 6;
export const LABEL_CHAR_WIDTH_PX = 13;
export const LABEL_NAME_LINE_PX = 32;
export const LABEL_STATS_LINE_PX = 24;
export const LABEL_MIN_LEFT_PX = 8;
export const LABEL_MAX_RIGHT_PX = 1710;
export const LABEL_MIN_TOP_PX = 4;
export const LABEL_MAX_BOTTOM_PX = PLOT_TOP_PX + PLOT_HEIGHT_PX - 8;
export const CROWD_RADIUS_PX = 180;
export const LABEL_OVERLAP_WEIGHT = 4;
export const BUBBLE_OVERLAP_WEIGHT = 3;
export const OWN_BUBBLE_OVERLAP_WEIGHT = 2;
export const DISTANCE_WEIGHT = 0.05;
export const CLAMP_SHIFT_WEIGHT = 1;
export const PREFER_RIGHT_PENALTY = 8;
export const MIDLINE_LABEL_WIDTH_PX = 160;
export const MIDLINE_LABEL_HEIGHT_PX = 28;
export const MIDLINE_LABEL_OFFSET_PX = 28;
export const CONNECTOR_MIN_PX = 16;

export type Rect = {
  left: number;
  top: number;
  width: number;
  height: number;
};

export type ScatterPoint = {
  id?: string;
  archetype: string;
  share_pct: number;
  win_rate_pct: number;
  matches: number;
};

export type PlacedPoint = {
  point: ScatterPoint;
  id: string;
  x: number;
  y: number;
  size: number;
  bubble: Rect;
  label: Rect;
};

type Candidate = {
  name: string;
  rect: Rect;
};

function scale(value: number, min: number, max: number, size: number): number {
  const span = Math.max(max - min, 1);
  return ((value - min) / span) * size;
}

export function overlapArea(a: Rect, b: Rect, pad = 0): number {
  const left = Math.max(a.left, b.left - pad);
  const top = Math.max(a.top, b.top - pad);
  const right = Math.min(a.left + a.width, b.left + b.width + pad);
  const bottom = Math.min(a.top + a.height, b.top + b.height + pad);
  if (right <= left || bottom <= top) return 0;
  return (right - left) * (bottom - top);
}

function clampRect(rect: Rect): Rect {
  const maxLeft = LABEL_MAX_RIGHT_PX - rect.width;
  const maxTop = LABEL_MAX_BOTTOM_PX - rect.height;
  return {
    left: Math.min(Math.max(rect.left, LABEL_MIN_LEFT_PX), maxLeft),
    top: Math.min(Math.max(rect.top, LABEL_MIN_TOP_PX), maxTop),
    width: rect.width,
    height: rect.height,
  };
}

export function labelSize(name: string): { width: number; height: number } {
  const charsPerLine = Math.max(1, Math.floor(LABEL_WIDTH_PX / LABEL_CHAR_WIDTH_PX));
  const lines = Math.max(1, Math.ceil(name.length / charsPerLine));
  return { width: LABEL_WIDTH_PX, height: lines * LABEL_NAME_LINE_PX + LABEL_STATS_LINE_PX };
}

function bubbleRect(x: number, y: number, size: number): Rect {
  return { left: x - size / 2, top: y - size / 2, width: size, height: size };
}

function candidates(x: number, y: number, size: number, width: number, height: number): Candidate[] {
  const radius = size / 2;
  const gap = LABEL_GAP_PX;
  return [
    { name: "right", rect: { left: x + radius + gap, top: y - height / 2, width, height } },
    { name: "left", rect: { left: x - radius - gap - width, top: y - height / 2, width, height } },
    { name: "above", rect: { left: x - width / 2, top: y - radius - gap - height, width, height } },
    { name: "below", rect: { left: x - width / 2, top: y + radius + gap, width, height } },
    { name: "ne", rect: { left: x + radius + gap, top: y - radius - gap - height, width, height } },
    { name: "se", rect: { left: x + radius + gap, top: y + radius + gap, width, height } },
    { name: "nw", rect: { left: x - radius - gap - width, top: y - radius - gap - height, width, height } },
    { name: "sw", rect: { left: x - radius - gap - width, top: y + radius + gap, width, height } },
  ];
}

function crowdCount(index: number, placed: { x: number; y: number }[]): number {
  const origin = placed[index];
  return placed.filter((other, otherIndex) => {
    if (otherIndex === index) return false;
    const dx = origin.x - other.x;
    const dy = origin.y - other.y;
    return dx * dx + dy * dy < CROWD_RADIUS_PX * CROWD_RADIUS_PX;
  }).length;
}

export function midlineLabelRect(midY: number): Rect {
  return {
    left: PLOT_LEFT_PX + PLOT_WIDTH_PX - MIDLINE_LABEL_WIDTH_PX,
    top: midY - MIDLINE_LABEL_OFFSET_PX,
    width: MIDLINE_LABEL_WIDTH_PX,
    height: MIDLINE_LABEL_HEIGHT_PX,
  };
}

export function placeScatterPoints(
  points: ScatterPoint[],
  minWin: number,
  maxWin: number,
  maxShare: number,
  midY: number,
): PlacedPoint[] {
  const maxMatches = Math.max(...points.map((point) => point.matches), 1);
  const laid = points.map((point) => {
    const size = MIN_BUBBLE_PX + (point.matches / maxMatches) * (MAX_BUBBLE_PX - MIN_BUBBLE_PX);
    const x = PLOT_LEFT_PX + scale(point.share_pct, 0, maxShare + AXIS_PAD_PCT, PLOT_WIDTH_PX);
    const y = PLOT_TOP_PX + PLOT_HEIGHT_PX - scale(point.win_rate_pct, minWin, maxWin, PLOT_HEIGHT_PX);
    return { point, id: point.id ?? point.archetype, x, y, size, bubble: bubbleRect(x, y, size) };
  });
  const obstacles: Rect[] = [midlineLabelRect(midY)];
  const order = laid
    .map((_, index) => index)
    .sort((left, right) => {
      const crowd = crowdCount(right, laid) - crowdCount(left, laid);
      if (crowd !== 0) return crowd;
      return laid[right].point.archetype.length - laid[left].point.archetype.length;
    });
  const labels: Array<Rect | undefined> = Array.from({ length: laid.length });
  for (const index of order) {
    const item = laid[index];
    const { width, height } = labelSize(item.point.archetype);
    let best: Rect | null = null;
    let bestScore = Number.POSITIVE_INFINITY;
    for (const candidate of candidates(item.x, item.y, item.size, width, height)) {
      const rect = clampRect(candidate.rect);
      let score = 0;
      for (const other of obstacles) score += overlapArea(rect, other, LABEL_PAD_PX) * LABEL_OVERLAP_WEIGHT;
      for (const other of labels) {
        if (other) score += overlapArea(rect, other, LABEL_PAD_PX) * LABEL_OVERLAP_WEIGHT;
      }
      for (const [otherIndex, other] of laid.entries()) {
        if (otherIndex === index) continue;
        score += overlapArea(rect, other.bubble, LABEL_PAD_PX) * BUBBLE_OVERLAP_WEIGHT;
      }
      score += overlapArea(rect, item.bubble) * OWN_BUBBLE_OVERLAP_WEIGHT;
      const centerX = rect.left + rect.width / 2;
      const centerY = rect.top + rect.height / 2;
      score += Math.hypot(centerX - item.x, centerY - item.y) * DISTANCE_WEIGHT;
      score += (Math.abs(rect.left - candidate.rect.left) + Math.abs(rect.top - candidate.rect.top)) * CLAMP_SHIFT_WEIGHT;
      if (candidate.name !== "right") score += PREFER_RIGHT_PENALTY;
      if (score < bestScore) {
        bestScore = score;
        best = rect;
      }
    }
    labels[index] = best ?? clampRect(candidates(item.x, item.y, item.size, width, height)[0].rect);
  }
  return laid.map((item, index) => ({ ...item, label: labels[index] as Rect }));
}

export function connector(
  bubbleX: number,
  bubbleY: number,
  size: number,
  label: Rect,
): { x1: number; y1: number; x2: number; y2: number } | null {
  const labelX = Math.min(Math.max(bubbleX, label.left), label.left + label.width);
  const labelY = Math.min(Math.max(bubbleY, label.top), label.top + label.height);
  const dx = labelX - bubbleX;
  const dy = labelY - bubbleY;
  const dist = Math.hypot(dx, dy);
  if (dist <= size / 2 + CONNECTOR_MIN_PX) return null;
  const scaleToEdge = size / 2 / dist;
  return {
    x1: bubbleX + dx * scaleToEdge,
    y1: bubbleY + dy * scaleToEdge,
    x2: labelX,
    y2: labelY,
  };
}
