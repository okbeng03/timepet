/** 容器层解析（纯函数，便于单测）：选组合、算坐标、按 userState 过滤、排序。 */

import type { RenderContext } from '../schema/render_context';
import type {
  Bounds,
  ComponentInstance,
  Layout,
  LayoutDefinition,
  Mode,
  PanelName,
  UiSchema,
  UiSchemaDefinition,
} from '../schema/types';

export interface PositionedInstance {
  panel: PanelName;
  instance: ComponentInstance;
  /** Stage 绝对坐标（panel 原点 + 实例相对坐标）。 */
  rect: { x: number; y: number; width: number; height: number };
  zIndex: number;
}

const PANEL_ORDER: PanelName[] = ['header', 'body', 'footer'];

export function selectLayout(
  definition: UiSchemaDefinition,
  mode: Mode,
  layout: Layout,
): LayoutDefinition | undefined {
  return definition.layouts.find((item) => item.mode === mode && item.layout === layout);
}

/**
 * 可见性：绑定用户实例按其 userState 白名单过滤；未绑定实例按全局 mode 过滤。
 */
export function isInstanceVisible(
  instance: ComponentInstance,
  mode: Mode,
  userStates: Partial<Record<string, Mode>>,
): boolean {
  if (instance.user) {
    const state = userStates[instance.user] ?? 'normal';
    return instance.show ? instance.show.includes(state) : true;
  }
  return instance.show ? instance.show.includes(mode) : true;
}

export function resolveInstances(schema: UiSchema, context: RenderContext): PositionedInstance[] {
  const layoutDef = selectLayout(schema.definition, context.mode, context.layout);
  if (!layoutDef) {
    return [];
  }

  const userStates: Partial<Record<string, Mode>> = {};
  for (const user of context.users) {
    userStates[user.userId] = user.userState;
  }

  const result: PositionedInstance[] = [];

  for (const panel of PANEL_ORDER) {
    const panelDef = layoutDef.panels[panel];
    if (!panelDef) {
      continue;
    }
    const [panelX, panelY] = panelDef.bounds as Bounds;

    for (const instance of panelDef.children) {
      if (!isInstanceVisible(instance, context.mode, userStates)) {
        continue;
      }
      const [x, y, width, height] = instance.bounds;
      result.push({
        panel,
        instance,
        rect: { x: panelX + x, y: panelY + y, width, height },
        zIndex: instance.zIndex ?? 0,
      });
    }
  }

  return result.sort((a, b) => a.zIndex - b.zIndex);
}
