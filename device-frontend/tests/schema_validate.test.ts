import { describe, expect, it } from 'vitest';

import { DEFAULT_SCHEMA } from '../src/schema/default_schema';
import type { LayoutDefinition, UiSchemaDefinition } from '../src/schema/types';
import { boundsOverlap, isInside, validateSchema } from '../src/schema/validate';

function cloneDefinition(): UiSchemaDefinition {
  return structuredClone(DEFAULT_SCHEMA.definition);
}

function layoutAt(definition: UiSchemaDefinition, index: number): LayoutDefinition {
  const layout = definition.layouts[index];
  if (!layout) {
    throw new Error(`layout ${index} missing`);
  }
  return layout;
}

describe('validateSchema', () => {
  it('默认四组合 schema 校验通过', () => {
    const result = validateSchema(cloneDefinition());
    expect(result.errors).toEqual([]);
    expect(result.ok).toBe(true);
  });

  it('缺少 mode×layout 组合时报错', () => {
    const definition = cloneDefinition();
    definition.layouts.pop();
    const result = validateSchema(definition);
    expect(result.ok).toBe(false);
    expect(result.errors.some((error) => error.includes('缺少布局组合'))).toBe(true);
  });

  it('panel 区域重叠时报错', () => {
    const definition = cloneDefinition();
    const layout = layoutAt(definition, 0);
    layout.panels.body.bounds = [0, 20, 800, 400];
    const result = validateSchema(definition);
    expect(result.errors.some((error) => error.includes('区域重叠'))).toBe(true);
  });

  it('实例 bounds 超出 panel 时报错', () => {
    const definition = cloneDefinition();
    const layout = layoutAt(definition, 0);
    const timeInstance = layout.panels.body.children[0];
    if (!timeInstance) {
      throw new Error('time instance missing');
    }
    timeInstance.bounds = [700, 0, 320, 120];
    const result = validateSchema(definition);
    expect(result.errors.some((error) => error.includes('超出 body 区域'))).toBe(true);
  });

  it('pet 实例缺少 key 时报错', () => {
    const definition = cloneDefinition();
    const layout = layoutAt(definition, 0);
    const petInstance = layout.panels.body.children[1];
    if (!petInstance) {
      throw new Error('pet instance missing');
    }
    delete petInstance.key;
    const result = validateSchema(definition);
    expect(result.errors.some((error) => error.includes('缺少 key'))).toBe(true);
  });

  it('实例 id 全局重复时报错', () => {
    const definition = cloneDefinition();
    const layout = layoutAt(definition, 0);
    const voice = layout.panels.footer.children[0];
    if (!voice) {
      throw new Error('voice instance missing');
    }
    voice.id = 'time-sn';
    const result = validateSchema(definition);
    expect(result.errors.some((error) => error.includes('id 全局重复'))).toBe(true);
  });

  it('同一用户出现多个 pet 时报错', () => {
    const definition = cloneDefinition();
    const layout = layoutAt(definition, 0);
    layout.panels.body.children.push({
      id: 'pet-extra',
      component: 'pet',
      user: 'user1',
      key: 'pet',
      bounds: [0, 0, 40, 40],
    });
    const result = validateSchema(definition);
    expect(result.errors.some((error) => error.includes('多个 pet 实例'))).toBe(true);
  });

  it('互斥 show 的两套 pet 允许共存，白名单有交集时报错', () => {
    const definition = cloneDefinition();
    const layout = layoutAt(definition, 3);
    const focusPet = layout.panels.body.children.find((child) => child.id === 'pet-u1-focus-df');
    if (!focusPet) {
      throw new Error('focus pet instance missing');
    }
    expect(validateSchema(definition).errors).toEqual([]);

    focusPet.show = ['normal', 'focus'];
    const result = validateSchema(definition);
    expect(result.errors.some((error) => error.includes('多个 pet 实例'))).toBe(true);
  });

  it('同一组合出现两个 date 时报错', () => {
    const definition = cloneDefinition();
    const layout = layoutAt(definition, 0);
    layout.panels.header.children.push({
      id: 'date-extra',
      component: 'date',
      bounds: [0, 0, 80, 20],
    });
    const result = validateSchema(definition);
    expect(result.errors.some((error) => error.includes('date 实例超过 1 个'))).toBe(true);
  });

  it('background 必须三选一', () => {
    const definition = cloneDefinition();
    definition.background = { type: 'color', color: '#fff', asset: '/bg.png' };
    const result = validateSchema(definition);
    expect(result.errors.some((error) => error.includes('background'))).toBe(true);
  });

  it('未绑定实例在同一 panel 内重复时报错', () => {
    const definition = cloneDefinition();
    const layout = layoutAt(definition, 0);
    layout.panels.body.children.push({
      id: 'time-extra',
      component: 'time',
      bounds: [0, 0, 40, 20],
    });
    const result = validateSchema(definition);
    expect(result.errors.some((error) => error.includes('未绑定实例 time 重复'))).toBe(true);
  });
});

describe('geometry helpers', () => {
  it('boundsOverlap 判定相邻不算重叠', () => {
    expect(boundsOverlap([0, 0, 800, 40], [0, 40, 800, 400])).toBe(false);
    expect(boundsOverlap([0, 0, 800, 60], [0, 40, 800, 400])).toBe(true);
  });

  it('isInside 判定边界与非法尺寸', () => {
    expect(isInside([0, 0, 800, 400], 800, 400)).toBe(true);
    expect(isInside([0, 0, 801, 400], 800, 400)).toBe(false);
    expect(isInside([0, 0, 0, 10], 800, 400)).toBe(false);
  });
});
