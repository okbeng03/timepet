/**
 * 颜色派生工具：组件只允许使用主题令牌，深浅色一律由令牌混算得到（宪法 III）。
 * 纯函数，便于单测；非法色值回退为黑色，避免 NaN 进入 Konva。
 */

export type Rgb = [number, number, number];

const BLACK: Rgb = [0, 0, 0];
const WHITE: Rgb = [255, 255, 255];

export function parseHexColor(value: string): Rgb | null {
  const text = value.trim().replace(/^#/, '');
  if (text.length === 3) {
    return [
      Number.parseInt(`${text[0]}${text[0]}`, 16),
      Number.parseInt(`${text[1]}${text[1]}`, 16),
      Number.parseInt(`${text[2]}${text[2]}`, 16),
    ];
  }
  if (text.length === 6) {
    return [
      Number.parseInt(text.slice(0, 2), 16),
      Number.parseInt(text.slice(2, 4), 16),
      Number.parseInt(text.slice(4, 6), 16),
    ];
  }
  return null;
}

function clampChannel(value: number): number {
  return Math.max(0, Math.min(255, Math.round(value)));
}

export function rgbToHex([r, g, b]: Rgb): string {
  return `#${[r, g, b]
    .map((value) => clampChannel(value).toString(16).padStart(2, '0'))
    .join('')}`;
}

function blend(from: Rgb, to: Rgb, ratio: number): Rgb {
  const t = Math.max(0, Math.min(1, ratio));
  return [
    from[0] + (to[0] - from[0]) * t,
    from[1] + (to[1] - from[1]) * t,
    from[2] + (to[2] - from[2]) * t,
  ];
}

/** 两色混合：t=0 取 a，t=1 取 b。 */
export function mixColor(a: string, b: string, t: number): string {
  return rgbToHex(blend(parseHexColor(a) ?? BLACK, parseHexColor(b) ?? BLACK, t));
}

/** 加深：amount=0 不变，amount=1 变黑。 */
export function shadeColor(color: string, amount: number): string {
  return rgbToHex(blend(parseHexColor(color) ?? BLACK, BLACK, amount));
}

/** 提亮：amount=0 不变，amount=1 变白。 */
export function tintColor(color: string, amount: number): string {
  return rgbToHex(blend(parseHexColor(color) ?? BLACK, WHITE, amount));
}

/** 粗略估算文本宽度：CJK 按 1em、数字 0.58em、其余 0.5em，用于图标与文字的整体居中。 */
export function estimateTextWidth(text: string, fontSize: number): number {
  let units = 0;
  for (const char of text) {
    if (/[\u3000-\u9fff\uff00-\uffef]/.test(char)) {
      units += 1;
    } else if (/[0-9]/.test(char)) {
      units += 0.58;
    } else if (char === ' ' || char === '·' || char === ':') {
      units += 0.32;
    } else {
      units += 0.52;
    }
  }
  return units * fontSize;
}
