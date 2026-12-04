/**
 * status 组件：浅蓝胶囊 + 铃铛 + 「无闹钟 ｜ ✓ 待办 N」（参考 UI）。
 * 胶囊宽度按内容自适应，并按实例 align 在 bounds 内左/中/右对齐。
 */

import { Group, Line, Rect, Text } from 'react-konva';

import type { ComponentRenderProps } from '../schema/registry';
import { estimateTextWidth, mixColor } from './color_mix';

export function formatStatus(hasAlarm: boolean, pendingTaskCount: number): string {
  return `${hasAlarm ? '已设闹钟' : '无闹钟'} · 待办 ${pendingTaskCount}`;
}

/** 图标与文字之间的固定间距，按胶囊高度等比缩放。 */
function layoutMetrics(pillHeight: number) {
  return {
    padding: pillHeight * 0.42,
    bellWidth: Math.max(11, pillHeight * 0.34),
    bellHeight: Math.max(11, pillHeight * 0.34) * 0.92,
    gapIconText: pillHeight * 0.2,
    gapDivider: pillHeight * 0.3,
    checkSize: pillHeight * 0.4,
    gapCheckText: pillHeight * 0.18,
  };
}

export function StatusComponent({ width, height, theme, user, instance }: ComponentRenderProps) {
  const status = user?.status ?? { hasAlarm: false, pendingTaskCount: 0 };
  const pillHeight = Math.min(height, Math.max(24, theme.sizes.large));
  const pillY = (height - pillHeight) / 2;
  const centerY = pillHeight / 2;

  const metrics = layoutMetrics(pillHeight);
  const alarmText = status.hasAlarm ? '已设闹钟' : '无闹钟';
  const taskText = `待办 ${status.pendingTaskCount}`;

  // 固定占位（图标、分隔线、间距）与可变文字分开算，超宽时等比缩字号
  const fixedWidth =
    metrics.padding * 2 +
    metrics.bellWidth +
    metrics.gapIconText +
    metrics.gapDivider +
    metrics.checkSize +
    metrics.gapCheckText +
    metrics.gapDivider;
  const baseFontSize = Math.max(11, Math.min(theme.font.size, pillHeight * 0.44));
  const textWidthAtBase =
    estimateTextWidth(alarmText, baseFontSize) + estimateTextWidth(taskText, baseFontSize);
  const availableText = Math.max(24, width - fixedWidth);
  const fontSize =
    textWidthAtBase > availableText
      ? Math.max(11, (baseFontSize * availableText) / textWidthAtBase)
      : baseFontSize;

  const alarmWidth = estimateTextWidth(alarmText, fontSize);
  const taskWidth = estimateTextWidth(taskText, fontSize);
  const contentWidth = fixedWidth + alarmWidth + taskWidth;
  const pillWidth = Math.round(Math.min(width, Math.max(120, contentWidth)));

  const align = instance.align ?? 'left';
  const pillX =
    align === 'center'
      ? (width - pillWidth) / 2
      : align === 'right'
        ? Math.max(0, width - pillWidth)
        : 0;

  const fill = mixColor(theme.colors.primary, theme.colors.background, 0.93);
  const stroke = mixColor(theme.colors.primary, theme.colors.background, 0.58);

  const bellX = pillX + metrics.padding;
  const alarmX = bellX + metrics.bellWidth + metrics.gapIconText;
  const dividerX = alarmX + alarmWidth + metrics.gapDivider;
  const checkX = dividerX + metrics.gapDivider;
  const taskX = checkX + metrics.checkSize + metrics.gapCheckText;

  return (
    <Group y={pillY}>
      <Rect
        x={pillX}
        width={pillWidth}
        height={pillHeight}
        cornerRadius={pillHeight / 2}
        fill={fill}
        stroke={stroke}
        strokeWidth={2}
        shadowColor={theme.colors.primary}
        shadowBlur={6}
        shadowOpacity={0.12}
        shadowOffsetY={2}
        perfectDrawEnabled={false}
      />
      {/* 铃铛：顶部提手 + 圆顶 + 铃舌 */}
      <Rect
        x={bellX + metrics.bellWidth * 0.38}
        y={centerY - metrics.bellHeight * 0.92}
        width={metrics.bellWidth * 0.24}
        height={metrics.bellHeight * 0.2}
        cornerRadius={2}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Rect
        x={bellX}
        y={centerY - metrics.bellHeight * 0.72}
        width={metrics.bellWidth}
        height={metrics.bellHeight}
        cornerRadius={[
          metrics.bellHeight * 0.62,
          metrics.bellHeight * 0.62,
          metrics.bellHeight * 0.16,
          metrics.bellHeight * 0.16,
        ]}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Rect
        x={bellX + metrics.bellWidth * 0.28}
        y={centerY + metrics.bellHeight * 0.3}
        width={metrics.bellWidth * 0.44}
        height={Math.max(2, metrics.bellHeight * 0.16)}
        cornerRadius={1}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Text
        x={alarmX}
        y={0}
        height={pillHeight}
        verticalAlign="middle"
        text={alarmText}
        fontSize={fontSize}
        fontFamily={theme.font.family}
        fontStyle="bold"
        fill={theme.colors.primary}
      />
      <Line
        points={[
          dividerX,
          centerY - pillHeight * 0.22,
          dividerX,
          centerY + pillHeight * 0.22,
        ]}
        stroke={stroke}
        strokeWidth={1.5}
        perfectDrawEnabled={false}
      />
      {/* 待办图标在文字左侧 */}
      <Rect
        x={checkX}
        y={centerY - metrics.checkSize / 2}
        width={metrics.checkSize}
        height={metrics.checkSize}
        cornerRadius={metrics.checkSize * 0.26}
        fill={theme.colors.success}
        perfectDrawEnabled={false}
      />
      <Line
        points={[
          checkX + metrics.checkSize * 0.26,
          centerY,
          checkX + metrics.checkSize * 0.44,
          centerY + metrics.checkSize * 0.2,
          checkX + metrics.checkSize * 0.76,
          centerY - metrics.checkSize * 0.22,
        ]}
        stroke={theme.colors.background}
        strokeWidth={Math.max(1.5, metrics.checkSize * 0.13)}
        lineCap="round"
        lineJoin="round"
        perfectDrawEnabled={false}
      />
      <Text
        x={taskX}
        y={0}
        width={taskWidth + 2}
        height={pillHeight}
        verticalAlign="middle"
        text={taskText}
        fontSize={fontSize}
        fontFamily={theme.font.family}
        fontStyle="bold"
        fill={theme.colors.primary}
        ellipsis
      />
    </Group>
  );
}
