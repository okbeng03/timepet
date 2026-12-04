/**
 * 城堡场景的像素插画色板：全部由主题颜色令牌派生（宪法 III）。
 * 换主题时天空、草地、城堡屋顶会一起变化，无需再改这份文件。
 */

import type { ThemeTokens } from '../schema/types';
import { mixColor, shadeColor, tintColor } from './color_mix';

export interface ScenePalette {
  skyTop: string;
  skyBottom: string;
  cloud: string;
  cloudShade: string;
  cloudOutline: string;
  hillFar: string;
  hillMid: string;
  hillLight: string;
  farStone: string;
  farStoneShade: string;
  farRoof: string;
  farTree: string;
  stone: string;
  stoneLight: string;
  stoneShade: string;
  stoneHighlight: string;
  roof: string;
  roofLight: string;
  roofDark: string;
  window: string;
  door: string;
  grass: string;
  grassLight: string;
  grassDark: string;
  leaf: string;
  leafLight: string;
  leafDark: string;
  trunk: string;
  wood: string;
  flower: string;
  flowerCore: string;
}

export function buildScenePalette(colors: ThemeTokens['colors']): ScenePalette {
  const { primary, secondary, background, accent, success, warning } = colors;
  const stone = mixColor(accent, background, 0.62);
  const leaf = mixColor(success, accent, 0.18);

  return {
    skyTop: tintColor(background, 0.4),
    skyBottom: mixColor(background, secondary, 0.26),
    cloud: tintColor(background, 0.72),
    cloudShade: mixColor(background, secondary, 0.32),
    cloudOutline: mixColor(secondary, background, 0.32),
    hillFar: mixColor(success, background, 0.74),
    hillMid: mixColor(success, background, 0.56),
    hillLight: mixColor(success, background, 0.84),
    farStone: mixColor(secondary, background, 0.36),
    farStoneShade: mixColor(secondary, background, 0.24),
    farRoof: mixColor(primary, background, 0.46),
    farTree: mixColor(success, background, 0.42),
    stone,
    stoneLight: tintColor(stone, 0.42),
    stoneShade: shadeColor(stone, 0.1),
    stoneHighlight: tintColor(stone, 0.66),
    roof: primary,
    roofLight: mixColor(primary, secondary, 0.5),
    roofDark: shadeColor(primary, 0.2),
    window: shadeColor(mixColor(primary, secondary, 0.3), 0.18),
    door: shadeColor(warning, 0.36),
    grass: mixColor(success, accent, 0.22),
    grassLight: tintColor(mixColor(success, accent, 0.3), 0.24),
    grassDark: shadeColor(mixColor(success, primary, 0.25), 0.12),
    leaf,
    leafLight: tintColor(leaf, 0.36),
    leafDark: shadeColor(leaf, 0.22),
    trunk: shadeColor(warning, 0.46),
    wood: shadeColor(warning, 0.34),
    flower: accent,
    flowerCore: tintColor(accent, 0.5),
  };
}
