/** UI schema / 主题的运行时类型（与 data-model.md、FR-018 对齐）。 */

export type Mode = 'normal' | 'focus';
export type Layout = 'single' | 'dual';
export type UserState = Mode;
export type PanelName = 'header' | 'body' | 'footer';
export type UserKey = 'user1' | 'user2';
export type Align = 'left' | 'center' | 'right';
export type VerticalAlign = 'top' | 'middle' | 'bottom';

/** [x, y, w, h]；panel 为 viewport 坐标，实例为所属 panel 坐标。 */
export type Bounds = [number, number, number, number];

export interface ComponentInstance {
  id: string;
  component: string;
  user?: UserKey;
  /** 绑定用户的 userState 白名单；未绑定时按全局 mode 过滤。 */
  show?: UserState[];
  bounds: Bounds;
  align?: Align;
  verticalAlign?: VerticalAlign;
  zIndex?: number;
  /** 仅分级组件（pet）使用，且 pet 实例必填。 */
  key?: string;
}

export interface PanelLayout {
  bounds: Bounds;
  children: ComponentInstance[];
}

export interface LayoutDefinition {
  mode: Mode;
  layout: Layout;
  panels: Record<PanelName, PanelLayout>;
}

export interface TransitionSpec {
  duration: number;
  easing: string;
}

export interface TransitionRule extends TransitionSpec {
  from: Mode;
  to: Mode;
}

export interface Transitions {
  default: TransitionSpec;
  rules: TransitionRule[];
}

export interface BackgroundSpec {
  type: 'color' | 'image' | 'component';
  color?: string;
  asset?: string;
  component?: string;
}

export interface SchemaDefinitions {
  modes: Mode[];
  layout: Layout[];
  panels: PanelName[];
  users: UserKey[];
}

export interface UiSchemaDefinition {
  viewport: {
    width: number;
    height: number;
    orientation: 'landscape' | 'portrait';
    pixelRatio: number;
  };
  themes: string[];
  background: BackgroundSpec;
  definitions: SchemaDefinitions;
  layouts: LayoutDefinition[];
  transitions: Transitions;
}

export interface UiSchema {
  id: string;
  version: number;
  name: string;
  definition: UiSchemaDefinition;
  active: boolean;
}

export interface ThemeTokens {
  colors: {
    primary: string;
    secondary: string;
    background: string;
    accent: string;
    success: string;
    warning: string;
  };
  font: { family: string; size: number; weight: number };
  spacing: { xs: number; sm: number; md: number; lg: number };
  sizes: { small: number; medium: number; large: number };
  countdown: { blueAbove: number; greenAbove: number; yellowAbove: number };
}

export interface Theme {
  id: string;
  name: string;
  tokens: ThemeTokens;
  version: number;
}
