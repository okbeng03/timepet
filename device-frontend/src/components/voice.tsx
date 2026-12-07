/** voice 组件：底部胶囊 + 麦克风图标 + 声波条，展示当前语音文本（FR-039）。 */

import { useEffect, useState } from 'react';
import { Group, Rect, Text } from 'react-konva';

import type { ComponentRenderProps } from '../schema/registry';
import { mixColor } from './color_mix';

const MAX_CHARS = 60;
const WAVE_BARS = 5;
const WAVE_INTERVAL_MS = 320;

export function voiceText(
  phase: string,
  text: string | undefined,
  fallback = '说唤醒词叫醒我',
): string {
  const trimmed = text?.trim();
  if (trimmed && trimmed.length > 0) {
    return trimmed.length > MAX_CHARS ? `${trimmed.slice(0, MAX_CHARS)}…` : trimmed;
  }
  switch (phase) {
    case 'listening':
      return '我在听…';
    case 'thinking':
      return '我想一想…';
    case 'speaking':
      return '……';
    case 'asr_partial':
      return '……';
    case 'idle':
    default:
      return fallback;
  }
}

export function VoiceComponent({ context, user, width, height, theme }: ComponentRenderProps) {
  const activeUser = context.users.find((item) => item.userId === context.activeUserId);
  const active = activeUser ?? user;
  const phase = active?.voice.phase ?? 'idle';
  // 待机提示面向所有用户：active_user_id 在会话结束后不会清空，不能据此只展示单个唤醒词。
  const wakeWords = context.users
    .map((item) => item.wakeWord?.trim())
    .filter((word): word is string => Boolean(word));
  const fallback = wakeWords.length
    ? `说${wakeWords.map((word) => `"${word}"`).join('或')}叫醒我`
    : undefined;
  const content = voiceText(phase, active?.voice.text, fallback);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setTick((value) => value + 1), WAVE_INTERVAL_MS);
    return () => clearInterval(timer);
  }, []);

  const pillWidth = Math.min(width, 460);
  const pillHeight = Math.min(height, 40);
  const originX = (width - pillWidth) / 2;
  const originY = (height - pillHeight) / 2;
  const fontSize = Math.max(11, Math.min(theme.font.size, pillHeight * 0.44));
  const idle = phase === 'idle';
  const stroke = mixColor(theme.colors.primary, theme.colors.background, 0.58);
  const barHeight = pillHeight * 0.4;
  const barSize = Math.max(3, pillHeight * 0.1);

  return (
    <Group x={originX} y={originY}>
      <Rect
        width={pillWidth}
        height={pillHeight}
        cornerRadius={pillHeight / 2}
        fill={theme.colors.background}
        stroke={stroke}
        strokeWidth={2}
        shadowColor={theme.colors.primary}
        shadowBlur={10}
        shadowOpacity={0.16}
        shadowOffsetY={2}
        perfectDrawEnabled={false}
      />
      <Rect
        x={pillHeight * 0.42}
        y={pillHeight * 0.22}
        width={Math.max(8, pillHeight * 0.3)}
        height={pillHeight * 0.36}
        cornerRadius={pillHeight * 0.15}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Rect
        x={pillHeight * 0.56}
        y={pillHeight * 0.58}
        width={2}
        height={pillHeight * 0.13}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Rect
        x={pillHeight * 0.42}
        y={pillHeight * 0.72}
        width={Math.max(9, pillHeight * 0.32)}
        height={2}
        cornerRadius={1}
        fill={theme.colors.primary}
        perfectDrawEnabled={false}
      />
      <Text
        x={pillHeight}
        y={0}
        width={Math.max(20, pillWidth - pillHeight - WAVE_BARS * 9 - 18)}
        height={pillHeight}
        align="center"
        verticalAlign="middle"
        text={content}
        fontSize={fontSize}
        fontFamily={theme.font.family}
        fontStyle="bold"
        fill={theme.colors.primary}
        ellipsis
      />
      {Array.from({ length: WAVE_BARS }, (_, index) => {
        const basePattern = [0.32, 0.62, 0.44, 0.74, 0.5];
        const wave = idle
          ? (basePattern[index] ?? 0.4)
          : 0.3 + Math.abs(Math.sin((tick + index * 1.7) * 0.85)) * 0.7;
        const heightNow = Math.max(barSize, barHeight * wave);
        return (
          <Rect
            key={`wave-${index}`}
            x={pillWidth - WAVE_BARS * 9 - 14 + index * 9}
            y={(pillHeight - heightNow) / 2}
            width={4}
            height={heightNow}
            cornerRadius={2}
            fill={idle ? mixColor(theme.colors.primary, theme.colors.background, 0.5) : theme.colors.secondary}
            perfectDrawEnabled={false}
          />
        );
      })}
    </Group>
  );
}
