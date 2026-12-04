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
  | 'earPink'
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
  | 'waveDeep'
  | 'question'
  | 'sparkle'
  | 'tear'
  | 'swirl'
  | 'glint';

export const PET_PALETTE: Record<PixelKind, string> = {
  outline: '#362418',
  fur: '#DD9965',
  furLight: '#E4A26C',
  furShade: '#C67E4E',
  earInner: '#A2603C',
  earPink: '#F0906C',
  ink: '#3A251D',
  noseLight: '#6C422A',
  muzzle: '#784830',
  blush: '#FC9C78',
  mouth: '#422A1E',
  tongue: '#F07E60',
  leaf: '#8AAE4E',
  leafDark: '#30361E',
  stem: '#789C42',
  grass: '#8AAE5A',
  grassDark: '#7EA24E',
  shadow: '#EAD2C0',
  wave: '#72A8D8',
  waveDeep: '#487EC6',
  question: '#4878C6',
  sparkle: '#FCCC54',
  tear: '#A8C6D2',
  swirl: '#5A4E5A',
  glint: '#F2F0EA',
};

/** 画布字符 → 色板键；`.` 为透明。 */
export const CHAR_KIND: Record<string, PixelKind> = {
  o: 'outline',
  f: 'fur',
  h: 'furLight',
  d: 'furShade',
  i: 'earInner',
  p: 'earPink',
  k: 'ink',
  j: 'noseLight',
  n: 'muzzle',
  m: 'muzzle',
  M: 'mouth',
  b: 'blush',
  u: 'tongue',
  l: 'leaf',
  v: 'leafDark',
  t: 'stem',
  g: 'grass',
  q: 'grassDark',
  s: 'shadow',
  a: 'wave',
  D: 'waveDeep',
  Q: 'question',
  A: 'question',
  S: 'sparkle',
  r: 'tear',
  w: 'swirl',
  e: 'glint',
};
