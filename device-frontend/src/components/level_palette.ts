/** 等级换装色板（FR-015）：与 UI 主题令牌分离的角色装饰色。 */

import type { PixelKind } from './pet_palette';

const LEVEL_ACCENTS = ['#FFD166', '#5C8FD8', '#B07BE8', '#F08C4A'];

/** 高等级改变装饰色，基础毛色保持不变。 */
export function paletteForLevel(
  level: number,
  base: Record<PixelKind, string>,
): Record<PixelKind, string> {
  if (level <= 1) {
    return { ...base };
  }
  return {
    ...base,
    sparkle: LEVEL_ACCENTS[(level - 2) % LEVEL_ACCENTS.length] ?? base.sparkle,
    leaf: level >= 3 ? '#6FD3A0' : base.leaf,
    blush: level >= 4 ? '#F7B8D0' : base.blush,
  };
}
