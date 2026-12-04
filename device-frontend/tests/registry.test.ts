import { beforeEach, describe, expect, it, vi } from 'vitest';

// 组件注册只涉及 renderer 引用，无需真实 Konva 渲染环境
vi.mock('react-konva', () => ({
  Stage: () => null,
  Layer: () => null,
  Group: () => null,
  Rect: () => null,
  Circle: () => null,
  Arc: () => null,
  Text: () => null,
}));

import { registerDefaultComponents } from '../src/components';
import {
  clearRegistry,
  getComponent,
  registerComponent,
  registeredComponentNames,
} from '../src/schema/registry';

beforeEach(() => {
  clearRegistry();
});

describe('组件注册表', () => {
  it('注册后可按名称查找', () => {
    const renderer = () => null;
    registerComponent('demo', renderer);
    expect(getComponent('demo')).toBe(renderer);
  });

  it('未注册组件返回 undefined（走占位）', () => {
    expect(getComponent('missing')).toBeUndefined();
  });

  it('内置组件集为 date/status/time/countdown/pet/oubu/voice/greeting 与 scene 背景', () => {
    registerDefaultComponents();
    expect(registeredComponentNames().sort()).toEqual([
      'countdown',
      'date',
      'greeting',
      'oubu',
      'pet',
      'scene',
      'status',
      'time',
      'voice',
    ]);
  });

  it('重复注册覆盖旧实现', () => {
    const first = () => null;
    const second = () => null;
    registerComponent('demo', first);
    registerComponent('demo', second);
    expect(getComponent('demo')).toBe(second);
  });
});
