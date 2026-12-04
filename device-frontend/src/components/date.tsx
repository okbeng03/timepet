/** date 组件：日历图标 + 年月日（FR-039），图标与文字整体按 align 对齐。 */

import { Group, Rect, Text } from 'react-konva';

import type { ComponentRenderProps } from '../schema/registry';
import { estimateTextWidth } from './color_mix';

const WEEKDAYS = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'] as const;

export function formatDate(date: Date): string {
  const weekday = WEEKDAYS[date.getDay()] ?? '';
  return `${date.getFullYear()}年${date.getMonth() + 1}月${date.getDate()}日 ${weekday}`;
}

export function DateComponent({ width, height, theme, instance }: ComponentRenderProps) {
  const text = formatDate(new Date());
  const fontSize = Math.max(11, Math.min(theme.font.size * 1.08, height * 0.62));
  const iconSize = Math.round(Math.min(height * 0.84, theme.sizes.small * 1.5));
  const gap = Math.round(height * 0.3);
  const textWidth = estimateTextWidth(text, fontSize);
  const totalWidth = iconSize + gap + textWidth;

  const align = instance.align ?? 'left';
  const startX =
    align === 'center'
      ? Math.max(0, (width - totalWidth) / 2)
      : align === 'right'
        ? Math.max(0, width - totalWidth)
        : 0;
  const iconY = (height - iconSize) / 2;
  const tabWidth = Math.max(2, iconSize * 0.12);
  const dot = Math.max(2, iconSize * 0.11);

  return (
    <Group>
      <Rect
        x={startX}
        y={iconY}
        width={iconSize}
        height={iconSize}
        cornerRadius={iconSize * 0.24}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Rect
        x={startX + iconSize * 0.14}
        y={iconY + iconSize * 0.34}
        width={iconSize * 0.72}
        height={iconSize * 0.54}
        cornerRadius={iconSize * 0.08}
        fill={theme.colors.background}
        perfectDrawEnabled={false}
      />
      <Rect
        x={startX + iconSize * 0.22}
        y={iconY - iconSize * 0.06}
        width={tabWidth}
        height={iconSize * 0.18}
        cornerRadius={tabWidth / 2}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Rect
        x={startX + iconSize * 0.68}
        y={iconY - iconSize * 0.06}
        width={tabWidth}
        height={iconSize * 0.18}
        cornerRadius={tabWidth / 2}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      {[0, 1].map((row) =>
        [0, 1, 2].map((col) => (
          <Rect
            key={`dot-${row}-${col}`}
            x={startX + iconSize * (0.24 + col * 0.2)}
            y={iconY + iconSize * (0.46 + row * 0.2)}
            width={dot}
            height={dot}
            fill={theme.colors.primary}
            opacity={0.85}
            perfectDrawEnabled={false}
          />
        )),
      )}
      <Text
        x={startX + iconSize + gap}
        y={0}
        width={Math.max(10, width - (startX + iconSize + gap))}
        height={height}
        align="left"
        verticalAlign="middle"
        text={text}
        fontSize={fontSize}
        fontFamily={theme.font.family}
        fontStyle="bold"
        fill={theme.colors.primary}
      />
    </Group>
  );
}
