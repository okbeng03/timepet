/** UI schema 校验（FR-018）：四组合齐全、panel 互斥、实例唯一性与越界。 */

import type { Bounds, Mode, PanelName, UiSchemaDefinition } from './types';

export interface ValidationResult {
  ok: boolean;
  errors: string[];
}

const PANELS: PanelName[] = ['header', 'body', 'footer'];
const MODES: Mode[] = ['normal', 'focus'];
const LAYOUTS = ['single', 'dual'] as const;

export function boundsOverlap(a: Bounds, b: Bounds): boolean {
  const [ax, ay, aw, ah] = a;
  const [bx, by, bw, bh] = b;
  return ax < bx + bw && bx < ax + aw && ay < by + bh && by < ay + ah;
}

export function isInside(inner: Bounds, panelWidth: number, panelHeight: number): boolean {
  const [x, y, w, h] = inner;
  return x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= panelWidth && y + h <= panelHeight;
}

function validateBackground(schema: UiSchemaDefinition, errors: string[]): void {
  const filled = [schema.background.color, schema.background.asset, schema.background.component]
    .filter((value): value is string => typeof value === 'string' && value.length > 0);
  if (filled.length !== 1) {
    errors.push('background 必须且只能设置 color / asset / component 之一');
  }
  const expected =
    schema.background.type === 'color'
      ? schema.background.color
      : schema.background.type === 'image'
        ? schema.background.asset
        : schema.background.component;
  if (!expected) {
    errors.push(`background.type=${schema.background.type} 缺少对应字段`);
  }
}

function validateTransitions(schema: UiSchemaDefinition, errors: string[]): void {
  for (const rule of schema.transitions.rules) {
    if (!MODES.includes(rule.from) || !MODES.includes(rule.to)) {
      errors.push('transitions.rules 的 from/to 只能是 normal 或 focus');
    }
    if (rule.duration < 0) {
      errors.push('transitions 时长不能为负');
    }
  }
}

/**
 * 校验整个 schema。
 * 绑定用户实例的唯一性按「同一 userState 下是否同时可见」判定：
 * 允许用互斥的 show 白名单为 normal/focus 各写一套实例，但任一状态下仍最多 1 个可见。
 */
export function validateSchema(schema: UiSchemaDefinition): ValidationResult {
  const errors: string[] = [];

  const combos = new Set(schema.layouts.map((item) => `${item.mode}:${item.layout}`));
  for (const mode of MODES) {
    for (const layout of LAYOUTS) {
      if (!combos.has(`${mode}:${layout}`)) {
        errors.push(`缺少布局组合：${mode} + ${layout}`);
      }
    }
  }

  validateBackground(schema, errors);
  validateTransitions(schema, errors);

  const seenIds = new Set<string>();

  for (const layoutDef of schema.layouts) {
    const label = `${layoutDef.mode}/${layoutDef.layout}`;
    const panelEntries: Array<[PanelName, Bounds]> = [];

    for (const panel of PANELS) {
      const panelDef = layoutDef.panels[panel];
      if (!panelDef) {
        errors.push(`[${label}] 缺少 panel：${panel}`);
        continue;
      }
      panelEntries.push([panel, panelDef.bounds]);
    }

    for (let i = 0; i < panelEntries.length; i += 1) {
      for (let j = i + 1; j < panelEntries.length; j += 1) {
        const first = panelEntries[i];
        const second = panelEntries[j];
        if (first && second && boundsOverlap(first[1], second[1])) {
          errors.push(`[${label}] panel ${first[0]} 与 ${second[0]} 区域重叠`);
        }
      }
    }

    // 记录每个 (user, component) 已声明的可见状态集合；无 show 视为两种状态都可见
    const perUserComponent = new Map<string, Mode[][]>();
    const unboundKeys = new Set<string>();
    let dateCount = 0;
    let timeCount = 0;

    for (const panel of PANELS) {
      const panelDef = layoutDef.panels[panel];
      if (!panelDef) {
        continue;
      }
      const [, , panelWidth, panelHeight] = panelDef.bounds;

      for (const child of panelDef.children) {
        const where = `[${label}] 实例 ${child.id}`;
        if (seenIds.has(child.id)) {
          errors.push(`实例 id 全局重复：${child.id}`);
        }
        seenIds.add(child.id);

        if (!isInside(child.bounds, panelWidth, panelHeight)) {
          errors.push(`${where} 的 bounds 超出 ${panel} 区域`);
        }

        if (child.component === 'pet' && (!child.key || child.key.length === 0)) {
          errors.push(`${where} 为 pet 实例但缺少 key`);
        }

        if (child.show) {
          for (const state of child.show) {
            if (!MODES.includes(state)) {
              errors.push(`${where} 的 show 含非法状态：${String(state)}`);
            }
          }
        }

        if (child.user) {
          const mapKey = `${child.user}:${child.component}`;
          const states: Mode[] = child.show ? [...child.show] : [...MODES];
          const seen = perUserComponent.get(mapKey) ?? [];
          if (seen.some((previous) => previous.some((state) => states.includes(state)))) {
            errors.push(`${where}：用户 ${child.user} 存在多个 ${child.component} 实例`);
          }
          seen.push(states);
          perUserComponent.set(mapKey, seen);
        } else {
          const unboundKey = `${panel}:${child.component}`;
          if (unboundKeys.has(unboundKey)) {
            errors.push(`${where}：${panel} 中未绑定实例 ${child.component} 重复`);
          }
          unboundKeys.add(unboundKey);
        }

        if (child.component === 'date') {
          dateCount += 1;
        }
        if (child.component === 'time') {
          timeCount += 1;
        }
      }
    }

    if (dateCount > 1) {
      errors.push(`[${label}] date 实例超过 1 个`);
    }
    if (timeCount > 1) {
      errors.push(`[${label}] time 实例超过 1 个`);
    }
  }

  return { ok: errors.length === 0, errors };
}
