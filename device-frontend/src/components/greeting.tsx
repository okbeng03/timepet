/** greeting 组件：浅蓝胶囊 + 像素星星，按时段给一句问候（参考 UI）。 */

import { useEffect, useMemo, useState } from 'react';
import { Group, Rect, Text } from 'react-konva';

import type { ComponentRenderProps } from '../schema/registry';
import { estimateTextWidth, mixColor } from './color_mix';

export function greetingText(date: Date): string {
  const hour = date.getHours();
  if (hour < 5) {
    return '夜深了，早点休息哦！';
  }
  if (hour < 11) {
    return '早上好，小朋友！';
  }
  if (hour < 13) {
    return '中午好，小朋友！';
  }
  if (hour < 18) {
    return '下午好，小朋友！';
  }
  return '晚上好，小朋友！';
}

export function GreetingComponent({ width, height, theme }: ComponentRenderProps) {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const timer = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(timer);
  }, []);

  const text = greetingText(now);
  const pillHeight = Math.min(height, 40);
  const pillY = (height - pillHeight) / 2;
  const fontSize = Math.max(11, Math.min(theme.font.size, pillHeight * 0.42));
  const textWidth = useMemo(() => estimateTextWidth(text, fontSize), [text, fontSize]);
  const iconSize = Math.round(pillHeight * 0.4);
  const gap = Math.round(pillHeight * 0.24);
  const pillWidth = Math.min(width, iconSize + gap + textWidth + pillHeight * 0.9);
  const iconX = pillHeight * 0.36;
  const centerY = pillHeight / 2;
  const arm = Math.max(2, iconSize * 0.18);

  return (
    <Group y={pillY}>
      <Rect
        width={pillWidth}
        height={pillHeight}
        cornerRadius={pillHeight / 2}
        fill={mixColor(theme.colors.secondary, theme.colors.background, 0.82)}
        stroke={mixColor(theme.colors.secondary, theme.colors.background, 0.52)}
        strokeWidth={2}
        perfectDrawEnabled={false}
      />
      {/* 像素星星：十字 + 四个角点 */}
      <Rect
        x={iconX + iconSize / 2 - arm / 2}
        y={centerY - iconSize / 2}
        width={arm}
        height={iconSize}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Rect
        x={iconX}
        y={centerY - arm / 2}
        width={iconSize}
        height={arm}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Rect
        x={iconX + iconSize * 0.12}
        y={centerY - iconSize * 0.34}
        width={arm * 0.7}
        height={arm * 0.7}
        fill={theme.colors.primary}
        opacity={0.6}
        perfectDrawEnabled={false}
      />
      <Rect
        x={iconX + iconSize * 0.78}
        y={centerY + iconSize * 0.2}
        width={arm * 0.7}
        height={arm * 0.7}
        fill={theme.colors.primary}
        opacity={0.6}
        perfectDrawEnabled={false}
      />
      <Text
        x={iconX + iconSize + gap}
        y={0}
        width={Math.max(10, pillWidth - (iconX + iconSize + gap) - pillHeight * 0.3)}
        height={pillHeight}
        align="left"
        verticalAlign="middle"
        text={text}
        fontSize={fontSize}
        fontFamily={theme.font.family}
        fontStyle="bold"
        fill={theme.colors.primary}
        ellipsis
      />
    </Group>
  );
}
