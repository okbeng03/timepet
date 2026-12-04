/** 等级徽章与宠物换装（FR-015/FR-039）：按积分推导等级并切换色板。 */

import { Group, Rect, Text } from 'react-konva';

import type { ThemeTokens } from '../schema/types';

export { paletteForLevel } from './level_palette';

// TODO:: 前台也配置了一份积分等级。会存在两边不同步的问题
export const LEVEL_THRESHOLDS: Readonly<Record<number, number>> = {
  1: 0,
  2: 50,
  3: 150,
  4: 300,
  5: 600,
};

/** 取满足阈值的最大等级。 */
export function levelForPoints(points: number): number {
  let level = 1;
  for (const [candidate, threshold] of Object.entries(LEVEL_THRESHOLDS)) {
    if (points >= threshold) {
      level = Math.max(level, Number(candidate));
    }
  }
  return level;
}

/** 宠物分级组件 id（构建期注册键，不做运行时加载）。 */
export function petComponentForLevel(level: number): string {
  return level <= 1 ? 'pet' : `pet-l${level}`;
}

export interface LevelBadgeProps {
  level: number;
  x: number;
  y: number;
  theme: ThemeTokens;
  celebrating?: boolean;
}

/** 1 级不显示徽章；升级瞬间用强调色高亮。 */
export function LevelBadge({ level, x, y, theme, celebrating = false }: LevelBadgeProps) {
  if (level <= 1 && !celebrating) {
    return null;
  }
  return (
    <Group x={x} y={y} listening={false}>
      <Rect
        width={56}
        height={18}
        cornerRadius={9}
        fill={celebrating ? theme.colors.accent : theme.colors.primary}
        opacity={0.85}
      />
      <Text
        text={`Lv.${level}`}
        x={0}
        y={0}
        width={56}
        height={18}
        align="center"
        verticalAlign="middle"
        fontSize={12}
        fontFamily={theme.font.family}
        fill={theme.colors.background}
      />
    </Group>
  );
}
