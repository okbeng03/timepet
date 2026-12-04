/** 过渡规则解析与插值（FR-038：from/to 仅按 mode 键，single↔dual 用 default）。 */

import type { Mode, TransitionSpec, Transitions } from '../schema/types';

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export function resolveTransition(
  transitions: Transitions,
  from: Mode,
  to: Mode,
): TransitionSpec {
  const rule = transitions.rules.find((item) => item.from === from && item.to === to);
  return rule ?? transitions.default;
}

export function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}

export function easeValue(easing: string, progress: number): number {
  const t = clamp01(progress);
  switch (easing) {
    case 'linear':
      return t;
    case 'easeIn':
      return t * t;
    case 'easeOut':
      return 1 - (1 - t) * (1 - t);
    case 'easeInOut':
    default:
      return t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
  }
}

export function lerp(from: number, to: number, progress: number): number {
  return from + (to - from) * clamp01(progress);
}

export function interpolateRect(from: Rect, to: Rect, progress: number): Rect {
  return {
    x: lerp(from.x, to.x, progress),
    y: lerp(from.y, to.y, progress),
    width: lerp(from.width, to.width, progress),
    height: lerp(from.height, to.height, progress),
  };
}
