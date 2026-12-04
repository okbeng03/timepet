/** time 组件：HH:mm 24 小时制，像素描边大字号 + 黄色火花（FR-039）。 */

import { useEffect, useMemo, useState } from 'react';
import { Group, Rect, Text } from 'react-konva';

import type { ComponentRenderProps } from '../schema/registry';
import { estimateTextWidth, mixColor } from './color_mix';

export function formatTime(date: Date): string {
  const hours = String(date.getHours()).padStart(2, '0');
  const minutes = String(date.getMinutes()).padStart(2, '0');
  return `${hours}:${minutes}`;
}

/** 字号按 bounds 自适应：以宽度为主约束，高度兜底。 */
export function timeFontSize(width: number, height: number): number {
  return Math.max(14, Math.min(width / 3.05, height * 0.92));
}

export function TimeComponent({ width, height, theme }: ComponentRenderProps) {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  const text = formatTime(now);
  const fontSize = timeFontSize(width, height);
  const strokeWidth = Math.max(3, fontSize * 0.08);
  const textWidth = useMemo(() => estimateTextWidth(text, fontSize), [text, fontSize]);
  const sparkLeft = Math.max(2, (width - textWidth) / 2 - fontSize * 0.22);
  const sparkTop = Math.max(0, (height - fontSize) / 2);

  return (
    <Group>
      <Rect
        x={sparkLeft}
        y={sparkTop}
        width={Math.max(3, fontSize * 0.07)}
        height={Math.max(3, fontSize * 0.07)}
        fill={theme.colors.accent}
        perfectDrawEnabled={false}
      />
      <Rect
        x={sparkLeft - fontSize * 0.1}
        y={sparkTop + fontSize * 0.14}
        width={Math.max(2, fontSize * 0.05)}
        height={Math.max(2, fontSize * 0.05)}
        fill={theme.colors.accent}
        opacity={0.86}
        perfectDrawEnabled={false}
      />
      <Rect
        x={sparkLeft + fontSize * 0.04}
        y={sparkTop + fontSize * 0.26}
        width={Math.max(2, fontSize * 0.045)}
        height={Math.max(2, fontSize * 0.045)}
        fill={theme.colors.accent}
        opacity={0.7}
        perfectDrawEnabled={false}
      />
      <Text
        x={0}
        y={0}
        width={width}
        height={height}
        align="center"
        verticalAlign="middle"
        text={text}
        fontSize={fontSize}
        fontFamily={theme.font.family}
        fontStyle="bold"
        fill={theme.colors.primary}
        stroke={theme.colors.background}
        strokeWidth={strokeWidth}
        fillAfterStrokeEnabled
        shadowColor={mixColor(theme.colors.primary, theme.colors.secondary, 0.5)}
        shadowOffsetY={strokeWidth * 0.7}
        shadowOpacity={0.45}
        shadowBlur={0}
      />
    </Group>
  );
}
