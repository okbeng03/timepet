/**
 * 卡皮巴拉角色插画色板：pet 是位图式插画而非 UI 元素，按设计稿（kapi.png）固定取色，
 * 不参与 UI 设计令牌体系（已确认：theme tokens 只约束文本等界面元素）。
 */

export type PixelKind =
  | 'outline'
  | 'fur'
  | 'furLight'
  | 'furShade'
  | 'earInner'
  | 'ink'
  | 'noseLight'
  | 'muzzle'
  | 'blush'
  | 'mouth'
  | 'tongue'
  | 'leaf'
  | 'leafDark'
  | 'stem'
  | 'grass'
  | 'grassDark'
  | 'shadow'
  | 'wave'
  | 'question'
  | 'sparkle'
  | 'tear'
  | 'swirl'
  | 'glint';

export const PET_PALETTE: Record<PixelKind, string> = {
  outline: '#4A2C1B',
  fur: '#C68A5C',
  furLight: '#D9A374',
  furShade: '#9C6138',
  earInner: '#7A4A2A',
  ink: '#2E1A10',
  noseLight: '#5A3520',
  muzzle: '#A2703F',
  blush: '#F2A0A0',
  mouth: '#43261B',
  tongue: '#E58C84',
  leaf: '#8CC46A',
  leafDark: '#4F8B3B',
  stem: '#6FA84E',
  grass: '#86BF63',
  grassDark: '#5E9A45',
  shadow: '#E7D9C3',
  wave: '#5C8FD8',
  question: '#3F78C8',
  sparkle: '#F7C948',
  tear: '#A6E3F0',
  swirl: '#6B6070',
  glint: '#FFFFFF',
};

/** 画布字符 → 色板键；`.` 为透明。 */
export const CHAR_KIND: Record<string, PixelKind> = {
  o: 'outline',
  f: 'fur',
  h: 'furLight',
  d: 'furShade',
  i: 'earInner',
  k: 'ink',
  j: 'noseLight',
  n: 'muzzle',
  b: 'blush',
  m: 'mouth',
  u: 'tongue',
  l: 'leaf',
  v: 'leafDark',
  t: 'stem',
  g: 'grass',
  q: 'grassDark',
  s: 'shadow',
  a: 'wave',
  Q: 'question',
  S: 'sparkle',
  r: 'tear',
  w: 'swirl',
  e: 'glint',
};
