/** 未注册组件的占位渲染（US5 AC3：占位 + 错误日志，不崩溃）。 */

import { useEffect } from 'react';
import { Group, Rect, Text } from 'react-konva';

import { apiPost } from '../services/http';
import type { ThemeTokens } from './types';

const reported = new Set<string>();

/** 未注册组件仅上报一次；失败静默，不打断儿童使用。 */
export function reportUnknownComponent(name: string): void {
  if (reported.has(name)) {
    return;
  }
  reported.add(name);
  void apiPost('/api/ui-schema/errors', { component: name, message: 'unregistered' }).catch(
    () => undefined,
  );
}

export interface ComponentPlaceholderProps {
  name: string;
  width: number;
  height: number;
  colors: ThemeTokens['colors'];
}

export function ComponentPlaceholder({ name, width, height, colors }: ComponentPlaceholderProps) {
  useEffect(() => {
    reportUnknownComponent(name);
  }, [name]);

  return (
    <Group>
      <Rect
        width={width}
        height={height}
        fill={colors.background}
        stroke={colors.accent}
        strokeWidth={1}
        dash={[4, 4]}
      />
      <Text
        text={`组件未注册：${name}`}
        width={width}
        height={height}
        align="center"
        verticalAlign="middle"
        fontSize={Math.max(12, Math.min(18, height / 4))}
        fill={colors.secondary}
      />
    </Group>
  );
}
