/** 默认主题 `default`：设计令牌 + 倒计时四档阈值（FR-039）。 */

import type { Theme } from './types';

export const DEFAULT_THEME: Theme = {
  id: 'theme-default',
  name: 'default',
  version: 1,
  tokens: {
    colors: {
      primary: '#3478E5',
      secondary: '#62C9ED',
      background: '#FFFDF7',
      accent: '#FFC857',
      success: '#65B96E',
      warning: '#F28B62',
    },
    font: {
      family: "'PingFang SC', 'Noto Sans SC', system-ui, sans-serif",
      size: 16,
      weight: 500,
    },
    spacing: { xs: 4, sm: 8, md: 16, lg: 24 },
    sizes: { small: 16, medium: 24, large: 36 },
    countdown: { blueAbove: 0.5, greenAbove: 0.25, yellowAbove: 0.1 },
  },
};

export const THEMES: Theme[] = [DEFAULT_THEME];
