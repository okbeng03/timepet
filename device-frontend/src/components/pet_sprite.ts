/**
 * 卡皮巴拉像素精灵：角色底图由 scripts/extract_kapi_pet.py 从视觉稿（kapi.png）提取，
 * 本文件只负责按状态/相位叠加装饰（声波楔形、问号、星星、眼泪、漩涡）并合并成矩形块。
 * 背景始终透明：底图里的 `.` 不落任何色块。
 */

import { CHAR_KIND, type PixelKind } from './pet_palette';
import {
  KAPI_BASE,
  KAPI_GRID,
  KAPI_QUESTION,
  KAPI_SPEAKING_CLOSED,
  KAPI_STARS,
  KAPI_SWIRL,
  KAPI_TEARS,
  KAPI_WEDGES,
  type KapiPatch,
} from './pet_sprite_data';

export const PET_STATES = ['idle', 'listening', 'thinking', 'speaking', 'happy', 'sad'] as const;
export type PetState = (typeof PET_STATES)[number];

export type EyeShape = 'open' | 'closed' | 'wide';
export type MouthShape = 'smile' | 'flat' | 'open';

export interface PetFrame {
  /** 状态原名：闭眼有弯眼、垂眼、半眯等多种画法，渲染时按状态区分。 */
  state: PetState;
  eye: EyeShape;
  mouth: MouthShape;
  /** 上下浮动格数（像素网格单位）。 */
  bob: number;
  /** 8 帧装饰动画相位：驱动喊话楔形、问号、星星与眼泪。 */
  phase: number;
}

export interface PetPixel {
  x: number;
  y: number;
  w: number;
  h: number;
  kind: PixelKind;
}

export const PET_GRID = KAPI_GRID;
export const PET_ANIMATION_FRAMES = 8;

export function isPetState(value: string): value is PetState {
  return (PET_STATES as readonly string[]).includes(value);
}

export function petFrame(state: PetState, tick: number): PetFrame {
  const safeTick = Number.isFinite(tick) ? Math.max(0, Math.floor(tick)) : 0;
  const phase = safeTick % PET_ANIMATION_FRAMES;
  // 组件 tick 为 200ms，浮动仍保持约 400ms 一拍
  const bob = [0, 1, 0, -1][Math.floor(safeTick / 2) % 4] ?? 0;
  switch (state) {
    case 'listening':
      return { state, eye: 'wide', mouth: 'flat', bob: 0, phase };
    case 'thinking':
      return { state, eye: 'closed', mouth: 'flat', bob: 1, phase };
    case 'speaking':
      // 说话时嘴两张两闭地开合（400ms 张 / 400ms 闭）
      return {
        state,
        eye: 'closed',
        mouth: phase % 4 < 2 ? 'open' : 'flat',
        bob: Math.floor(safeTick / 2) % 2,
        phase,
      };
    case 'happy':
      return { state, eye: 'closed', mouth: 'open', bob, phase };
    case 'sad':
      return { state, eye: 'closed', mouth: 'flat', bob: 0, phase };
    case 'idle':
    default:
      return { state, eye: 'open', mouth: 'smile', bob, phase };
  }
}

type Canvas = string[][];

const EMPTY = '.';

function createCanvas(): Canvas {
  return Array.from({ length: PET_GRID.height }, () =>
    Array.from({ length: PET_GRID.width }, () => EMPTY),
  );
}

function put(canvas: Canvas, x: number, y: number, char: string): void {
  const line = canvas[y];
  if (!line || x < 0 || x >= PET_GRID.width) {
    return;
  }
  line[x] = char;
}

function stamp(canvas: Canvas, x: number, y: number, patch: readonly string[]): void {
  patch.forEach((row, rowIndex) => {
    [...row].forEach((char, colIndex) => {
      if (char !== EMPTY) {
        put(canvas, x + colIndex, y + rowIndex, char);
      }
    });
  });
}

function stampPatch(
  canvas: Canvas,
  patch: KapiPatch,
  dx = 0,
  dy = 0,
  recolor?: (char: string) => string,
): void {
  const rows = recolor ? patch.rows.map((row) => [...row].map(recolor).join('')) : patch.rows;
  stamp(canvas, patch.x + dx, patch.y + dy, rows);
}

/**
 * 按比例缩小 patch（任意命中即填充，避免缩放后出现断口），
 * 用于声波楔形的伸缩与星星的闪烁。
 */
function scalePatch(rows: readonly string[], factor: number): readonly string[] {
  const height = rows.length;
  const width = rows[0]?.length ?? 0;
  if (factor >= 1 || height < 3 || width < 3) {
    return rows;
  }
  const nextHeight = Math.max(2, Math.round(height * factor));
  const nextWidth = Math.max(2, Math.round(width * factor));
  const out: string[] = [];
  for (let j = 0; j < nextHeight; j += 1) {
    const y0 = Math.floor((j * height) / nextHeight);
    const y1 = Math.max(y0 + 1, Math.floor(((j + 1) * height) / nextHeight));
    let line = '';
    for (let i = 0; i < nextWidth; i += 1) {
      const x0 = Math.floor((i * width) / nextWidth);
      const x1 = Math.max(x0 + 1, Math.floor(((i + 1) * width) / nextWidth));
      let fill = EMPTY;
      for (let yy = y0; yy < y1 && fill === EMPTY; yy += 1) {
        for (let xx = x0; xx < x1; xx += 1) {
          const char = rows[yy]?.[xx] ?? EMPTY;
          if (char !== EMPTY) {
            fill = char;
            break;
          }
        }
      }
      line += fill;
    }
    out.push(line);
  }
  return out;
}

/**
 * 喊话楔形：参考 kapi.png 的三枚「/ - \」，listening 黄 / speaking 蓝共用同一组形状与动画。
 * 楔形内侧尖端（靠头部一侧）固定，只在长度与粗细上按相位伸缩，像声波一样一环环推出去。
 */
const WEDGE_FACTORS: readonly number[] = [1, 0.85, 0.7, 0.55, 0.7, 0.85, 1, 0.85];

function paintWedges(canvas: Canvas, phase: number, chars: readonly string[]): void {
  KAPI_WEDGES.forEach((wedge, index) => {
    const factor = WEDGE_FACTORS[(phase + index * 3) % WEDGE_FACTORS.length] ?? 1;
    const rows = scalePatch(wedge.rows, factor);
    const dy = Math.round((wedge.rows.length - rows.length) / 2);
    const char = chars[index] ?? chars[0] ?? 'S';
    stampPatch(canvas, { x: wedge.x, y: wedge.y + dy, rows }, 0, 0, (source) =>
      source === EMPTY ? EMPTY : char,
    );
  });
}

/** thinking 的问号：整体左右摇摆。 */
const QUESTION_SWAY: readonly number[] = [0, 1, 2, 1, 0, -1, -2, -1];

function paintQuestion(canvas: Canvas, phase: number): void {
  stampPatch(canvas, KAPI_QUESTION, QUESTION_SWAY[phase] ?? 0, 0);
}

/** happy 的星星：大小交替闪烁，中间留两帧空档。 */
function paintStars(canvas: Canvas, phase: number): void {
  KAPI_STARS.forEach((star, index) => {
    const step = (phase + index * 3) % PET_ANIMATION_FRAMES;
    if (step >= 6) {
      return;
    }
    const rows = scalePatch(star.rows, step % 2 === 0 ? 1 : 0.7);
    const dx = Math.round(((star.rows[0]?.length ?? 0) - (rows[0]?.length ?? 0)) / 2);
    const dy = Math.round((star.rows.length - rows.length) / 2);
    stampPatch(canvas, { x: star.x + dx, y: star.y + dy, rows });
  });
}

/**
 * sad 的眼泪：泪痕先从眼角往下长，长满后从上方收窄滑落，八帧循环。
 * 漩涡保持视觉稿原样。
 */
const TEAR_FROM: readonly number[] = [0, 0, 0, 0, 0, 1, 3, 5];
const TEAR_TO: readonly number[] = [3, 5, 7, 9, 10, 10, 10, 10];

function paintTears(canvas: Canvas, phase: number): void {
  const from = TEAR_FROM[phase] ?? 0;
  const to = TEAR_TO[phase] ?? 10;
  KAPI_TEARS.forEach((tear) => {
    const rows = tear.rows.slice(from, to);
    if (rows.length === 0) {
      return;
    }
    stampPatch(canvas, { x: tear.x, y: tear.y + from, rows });
  });
}

function paintDecor(canvas: Canvas, frame: PetFrame): void {
  const { phase, state } = frame;
  switch (state) {
    case 'listening':
      paintWedges(canvas, phase, ['S', 'S', 'S']);
      return;
    case 'speaking':
      // 视觉稿里上下两枚是浅蓝、中间一枚是深蓝
      paintWedges(canvas, phase, ['a', 'D', 'a']);
      return;
    case 'thinking':
      paintQuestion(canvas, phase);
      return;
    case 'happy':
      paintStars(canvas, phase);
      return;
    case 'sad':
      stampPatch(canvas, KAPI_SWIRL);
      paintTears(canvas, phase);
      return;
    case 'idle':
    default:
      return;
  }
}

/** 贪心合并：先尽量向右扩展同色块，再整体向下延伸，压缩 Konva 节点数。 */
function canvasToPixels(canvas: Canvas): PetPixel[] {
  const pixels: PetPixel[] = [];
  const used = canvas.map((row) => row.map(() => false));

  for (let y = 0; y < PET_GRID.height; y += 1) {
    for (let x = 0; x < PET_GRID.width; x += 1) {
      const char = canvas[y]?.[x] ?? EMPTY;
      if (char === EMPTY || used[y]?.[x]) {
        continue;
      }
      const kind = CHAR_KIND[char];
      if (!kind) {
        continue;
      }

      let width = 1;
      while (
        x + width < PET_GRID.width &&
        canvas[y]?.[x + width] === char &&
        !used[y]?.[x + width]
      ) {
        width += 1;
      }

      let height = 1;
      let extend = true;
      while (extend && y + height < PET_GRID.height) {
        for (let i = 0; i < width; i += 1) {
          if (canvas[y + height]?.[x + i] !== char || used[y + height]?.[x + i]) {
            extend = false;
            break;
          }
        }
        if (extend) {
          height += 1;
        }
      }

      for (let row = y; row < y + height; row += 1) {
        for (let col = x; col < x + width; col += 1) {
          const line = used[row];
          if (line) {
            line[col] = true;
          }
        }
      }

      pixels.push({ x, y, w: width, h: height, kind });
    }
  }

  return pixels;
}

/**
 * 像素块栅格化：把每一列/行的网格线取整。
 * 相邻色块共用同一条整数边界，Canvas 填充不再抗锯齿，避免拼接处的 1px 缝隙。
 */
export function petGridEdges(start: number, unit: number, count: number): number[] {
  return Array.from({ length: count + 1 }, (_, index) => Math.round(start + index * unit));
}

/** 六态像素表：返回可直接交给 Konva Rect 的色块。 */
export function petPixels(frame: PetFrame): PetPixel[] {
  const canvas = createCanvas();
  const base =
    frame.state === 'speaking' && frame.mouth !== 'open'
      ? KAPI_SPEAKING_CLOSED
      : KAPI_BASE[frame.state];
  base.forEach((row, y) => {
    [...row].forEach((char, x) => {
      if (char !== EMPTY) {
        put(canvas, x, y, char);
      }
    });
  });
  paintDecor(canvas, frame);
  return canvasToPixels(canvas);
}
