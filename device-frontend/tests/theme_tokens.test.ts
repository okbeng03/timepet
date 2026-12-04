import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

import { describe, expect, it, vi } from 'vitest';

vi.mock('react-konva', () => ({
  Stage: () => null,
  Layer: () => null,
  Group: () => null,
  Rect: () => null,
  Circle: () => null,
  Arc: () => null,
  Text: () => null,
}));

import { buildScenePalette } from '../src/components/scene_palette';
import { timeFontSize } from '../src/components/time';
import { DEFAULT_THEME } from '../src/schema/default_theme';

const COMPONENT_DIR = join(process.cwd(), 'src', 'components');

describe('主题令牌', () => {
  it('字号档位为 16/24/36', () => {
    expect(DEFAULT_THEME.tokens.sizes).toEqual({ small: 16, medium: 24, large: 36 });
  });

  it('倒计时四档阈值默认 0.5/0.25/0.1', () => {
    expect(DEFAULT_THEME.tokens.countdown).toEqual({
      blueAbove: 0.5,
      greenAbove: 0.25,
      yellowAbove: 0.1,
    });
  });

  it('颜色 / 字体 / 间距令牌完整', () => {
    const { colors, font, spacing } = DEFAULT_THEME.tokens;
    expect(Object.keys(colors).sort()).toEqual([
      'accent',
      'background',
      'primary',
      'secondary',
      'success',
      'warning',
    ]);
    expect(font.family.length).toBeGreaterThan(0);
    expect(font.weight).toBeGreaterThan(0);
    expect(spacing.md).toBeGreaterThan(spacing.sm);
  });

  it('组件源码不得硬编码颜色值（宪法 III）', () => {
    const files = readdirSync(COMPONENT_DIR).filter((file) => file.endsWith('.tsx'));
    expect(files.length).toBeGreaterThanOrEqual(6);

    for (const file of files) {
      const source = readFileSync(join(COMPONENT_DIR, file), 'utf8');
      expect(source, `${file} 含硬编码颜色`).not.toMatch(/#[0-9a-fA-F]{3,8}\b/);
      expect(source, `${file} 含 rgb() 硬编码`).not.toMatch(/\brgba?\(/);
    }
  });

  it('time 字号随 bounds 自适应', () => {
    expect(timeFontSize(320, 120)).toBeGreaterThan(timeFontSize(160, 120));
    expect(timeFontSize(320, 120)).toBeGreaterThan(14);
  });

  it('背景场景色板由令牌派生：改 primary/background 会换色', () => {
    const base = buildScenePalette(DEFAULT_THEME.tokens.colors);
    const alt = buildScenePalette({
      ...DEFAULT_THEME.tokens.colors,
      primary: '#D64545',
      background: '#F1F7FF',
    });

    expect(base.roof).toBe(DEFAULT_THEME.tokens.colors.primary);
    expect(alt.roof).not.toBe(base.roof);
    expect(alt.skyTop).not.toBe(base.skyTop);
    expect(alt.stone).not.toBe(base.stone);
  });
});
