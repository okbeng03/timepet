/**
 * countdown 组件：中心时间 + 分段色环（四档着色），番茄阶段 icon（FR-039）。
 * 色环参考 Tick-Time 计时器：一圈短刻度，从 3 点方向顺时针按「红 → 黄 → 绿 → 蓝」
 * 四色等分（每色 1/4 圈），剩余时间占几成，就点亮到对应刻度；
 * 中心数字的四档颜色仍取主题阈值（对应 FR-039 的 0.5 / 0.25 / 0.1）。
 */

import { Group, Line, Text } from 'react-konva';

import type { ComponentRenderProps } from '../schema/registry';
import type { ThemeTokens } from '../schema/types';

export type CountdownZone = 'blue' | 'green' | 'yellow' | 'red';

/** 环上的分段数：60 段（步长 6°），刻度更密，接近实体计时器的表盘。 */
export const RING_SEGMENTS = 60;

/** 分段缝隙（度）：留 1.6° 让刻度短而密；平头描边才能看见缝隙。 */
export const RING_GAP_DEG = 1.6;

/** 四色环按设计稿等分（每色 1/4 圈）；数字颜色仍走主题四档阈值。 */
export function ringZone(scale: number): CountdownZone {
  if (scale >= 0.75) {
    return 'blue';
  }
  if (scale >= 0.5) {
    return 'green';
  }
  if (scale >= 0.25) {
    return 'yellow';
  }
  return 'red';
}

export function countdownZone(
  remainingRatio: number,
  thresholds: ThemeTokens['countdown'],
): CountdownZone {
  if (remainingRatio >= thresholds.blueAbove) {
    return 'blue';
  }
  if (remainingRatio >= thresholds.greenAbove) {
    return 'green';
  }
  if (remainingRatio >= thresholds.yellowAbove) {
    return 'yellow';
  }
  return 'red';
}

export function zoneColor(zone: CountdownZone, colors: ThemeTokens['colors']): string {
  switch (zone) {
    case 'blue':
      return colors.primary;
    case 'green':
      return colors.success;
    case 'yellow':
      return colors.accent;
    case 'red':
    default:
      return colors.warning;
  }
}

export function formatRemaining(totalSeconds: number): string {
  const safe = Math.max(0, Math.floor(totalSeconds));
  const minutes = String(Math.floor(safe / 60)).padStart(2, '0');
  const seconds = String(safe % 60).padStart(2, '0');
  return `${minutes}:${seconds}`;
}

export function phaseIcon(phase?: 'focus' | 'break'): string | null {
  if (phase === 'focus') {
    return '🍅';
  }
  if (phase === 'break') {
    return '☕';
  }
  return null;
}

/** 第 index 段代表的刻度：0 为刻度起点（快用完），1 为满格。 */
export function segmentScale(index: number, segments = RING_SEGMENTS): number {
  return (index + 0.5) / segments;
}

/** 弧段取点：Konva 角度 0° 指向 3 点方向、顺时针为正。 */
export function arcPoints(
  centerX: number,
  centerY: number,
  radius: number,
  startDeg: number,
  sweepDeg: number,
  steps = 3,
): number[] {
  const points: number[] = [];
  for (let step = 0; step <= steps; step += 1) {
    const deg = startDeg + (sweepDeg * step) / steps;
    const rad = (deg * Math.PI) / 180;
    points.push(centerX + Math.cos(rad) * radius, centerY + Math.sin(rad) * radius);
  }
  return points;
}

export interface RingSegment {
  key: number;
  points: number[];
  color: string;
  /** 该刻度落在剩余时间内则点亮，否则只留暗轨道。 */
  lit: boolean;
}

/** 按剩余比例点亮刻度：刻度值 ≤ 剩余比例即视为「还在预算内」。 */
export function ringSegments(
  ratio: number,
  centerX: number,
  centerY: number,
  radius: number,
  colors: ThemeTokens['colors'],
): RingSegment[] {
  const step = 360 / RING_SEGMENTS;
  const sweep = step - RING_GAP_DEG;
  return Array.from({ length: RING_SEGMENTS }, (_, index) => {
    const scale = segmentScale(index);
    return {
      key: index,
      points: arcPoints(centerX, centerY, radius, index * step + RING_GAP_DEG / 2, sweep),
      color: zoneColor(ringZone(scale), colors),
      lit: scale <= ratio,
    };
  });
}

export function CountdownComponent({
  user,
  width,
  height,
  theme,
  context,
}: ComponentRenderProps) {
  const countdown = user?.countdown;
  const size = Math.min(width, height);
  const centerX = width / 2;
  const centerY = height / 2;
  const thickness = Math.max(6, size * 0.085);
  const radius = Math.max(18, size / 2 - thickness / 2 - 2);
  // focus+dual 的环内还要放宠物：中心时间整体上移，把下半圈让出来
  const timeShift = context.mode === 'focus' && context.layout === 'dual' ? size * 0.23 : 0;

  if (!countdown) {
    return (
      <Text
        text="没有进行中的倒计时"
        width={width}
        height={height}
        align="center"
        verticalAlign="middle"
        fontSize={Math.max(12, theme.sizes.small)}
        fontFamily={theme.font.family}
        fill={theme.colors.secondary}
      />
    );
  }

  const ratio =
    countdown.totalSeconds > 0
      ? Math.min(1, Math.max(0, countdown.remainingSeconds / countdown.totalSeconds))
      : 0;
  const zone = countdownZone(ratio, theme.countdown);
  const color = zoneColor(zone, theme.colors);
  const fontSize = Math.max(14, Math.min(size * 0.22, theme.sizes.large));
  const icon = phaseIcon(countdown.phase);
  const segments = ringSegments(ratio, centerX, centerY, radius, theme.colors);

  return (
    <Group>
      {segments.map((segment) => (
        <Line
          key={segment.key}
          points={segment.points}
          stroke={segment.color}
          strokeWidth={thickness}
          lineCap="butt"
          opacity={segment.lit ? 1 : 0.16}
          perfectDrawEnabled={false}
        />
      ))}
      <Text
        text={formatRemaining(countdown.remainingSeconds)}
        width={width}
        height={height - timeShift * 2}
        align="center"
        verticalAlign="middle"
        fontSize={fontSize}
        fontFamily={theme.font.family}
        fontStyle="bold"
        fill={color}
      />
      {icon ? (
        <Text
          text={icon}
          x={centerX - fontSize * 0.4}
          y={centerY + fontSize * 0.7 - timeShift}
          fontSize={Math.max(12, fontSize * 0.7)}
        />
      ) : null}
    </Group>
  );
}
