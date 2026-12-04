import { describe, expect, it } from 'vitest';

import { isInstanceVisible, resolveInstances, selectLayout } from '../src/canvas/resolve';
import { DEFAULT_SCHEMA } from '../src/schema/default_schema';
import { DEFAULT_THEME } from '../src/schema/default_theme';
import type { RenderContext, UserContext } from '../src/schema/render_context';
import type { UserKey, UserState } from '../src/schema/types';

function makeUser(userId: UserKey, userState: UserState): UserContext {
  return {
    userId,
    userState,
    petState: 'idle',
    level: 1,
    pointsTotal: 0,
    wakeWord: '卡皮',
    voice: { phase: 'idle' },
    countdown: null,
    pomodoro: null,
    usageLimit: { reached: false, remaining: 5 },
    status: { hasAlarm: false, pendingTaskCount: 0 },
  };
}

function makeContext(overrides: Partial<RenderContext> = {}): RenderContext {
  return {
    mode: 'normal',
    layout: 'single',
    activeUserId: 'user1',
    users: [makeUser('user1', 'normal')],
    transition: null,
    theme: DEFAULT_THEME.tokens,
    ...overrides,
  };
}

describe('selectLayout', () => {
  it('按 mode 与 layout 选中对应组合', () => {
    expect(selectLayout(DEFAULT_SCHEMA.definition, 'focus', 'dual')?.layout).toBe('dual');
    expect(selectLayout(DEFAULT_SCHEMA.definition, 'focus', 'dual')?.mode).toBe('focus');
    expect(selectLayout(DEFAULT_SCHEMA.definition, 'normal', 'single')?.mode).toBe('normal');
  });
});

describe('isInstanceVisible', () => {
  it('绑定用户实例按该用户 userState 白名单过滤', () => {
    const instance = {
      id: 'x',
      component: 'countdown',
      user: 'user1' as const,
      show: ['focus' as const],
      bounds: [0, 0, 10, 10] as [number, number, number, number],
    };
    expect(isInstanceVisible(instance, 'normal', { user1: 'normal' })).toBe(false);
    expect(isInstanceVisible(instance, 'normal', { user1: 'focus' })).toBe(true);
  });

  it('未绑定实例按全局 mode 过滤', () => {
    const instance = {
      id: 'y',
      component: 'voice',
      show: ['focus' as const],
      bounds: [0, 0, 10, 10] as [number, number, number, number],
    };
    expect(isInstanceVisible(instance, 'normal', {})).toBe(false);
    expect(isInstanceVisible(instance, 'focus', {})).toBe(true);
  });
});

describe('resolveInstances', () => {
  const centeredY = 56 + (368 - 240) / 2;

  it('实例坐标为 panel 原点 + 实例相对坐标', () => {
    const positioned = resolveInstances(DEFAULT_SCHEMA, makeContext());
    const time = positioned.find((item) => item.instance.id === 'time-sn');

    expect(time?.panel).toBe('body');
    expect(time?.rect).toEqual({ x: 40, y: 116, width: 380, height: 160 });
  });

  it('single+focus 组合渲染 countdown 与收缩后的 time', () => {
    const positioned = resolveInstances(
      DEFAULT_SCHEMA,
      makeContext({ mode: 'focus', users: [makeUser('user1', 'focus')] }),
    );
    const ids = positioned.map((item) => item.instance.id);

    expect(ids).toContain('countdown-u1-sf');
    expect(ids).toContain('time-sf');
    expect(ids).not.toContain('time-sn');
  });

  it('dual+focus 按各用户 userState 的 show 白名单过滤实例', () => {
    const positioned = resolveInstances(
      DEFAULT_SCHEMA,
      makeContext({
        mode: 'focus',
        layout: 'dual',
        users: [makeUser('user1', 'focus'), makeUser('user2', 'normal')],
      }),
    );
    const ids = positioned.map((item) => item.instance.id);

    // user1 focus：右侧显示倒计时环 + 环内小宠物
    expect(ids).toContain('countdown-u1-df');
    expect(ids).toContain('pet-u1-focus-df');
    expect(ids).not.toContain('pet-u1-df');
    // user2 normal：左侧显示大宠物，其倒计时环隐藏
    expect(ids).toContain('pet-u2-df');
    expect(ids).not.toContain('countdown-u2-df');
    expect(ids).not.toContain('pet-u2-focus-df');
  });

  it('dual+focus 切换到 user2 focus 时左右两套实例互换', () => {
    const positioned = resolveInstances(
      DEFAULT_SCHEMA,
      makeContext({
        mode: 'focus',
        layout: 'dual',
        users: [makeUser('user1', 'normal'), makeUser('user2', 'focus')],
      }),
    );
    const ids = positioned.map((item) => item.instance.id);

    expect(ids).toContain('countdown-u2-df');
    expect(ids).toContain('pet-u2-focus-df');
    expect(ids).toContain('pet-u1-df');
    expect(ids).not.toContain('countdown-u1-df');
    expect(ids).not.toContain('pet-u1-focus-df');
    expect(ids).not.toContain('pet-u2-df');
  });

  it('dual+focus 两个用户都 focus 时两套倒计时同时出现', () => {
    const positioned = resolveInstances(
      DEFAULT_SCHEMA,
      makeContext({
        mode: 'focus',
        layout: 'dual',
        users: [makeUser('user1', 'focus'), makeUser('user2', 'focus')],
      }),
    );
    const ids = positioned.map((item) => item.instance.id);

    expect(ids).toEqual(
      expect.arrayContaining([
        'countdown-u1-df',
        'countdown-u2-df',
        'pet-u1-focus-df',
        'pet-u2-focus-df',
      ]),
    );
    expect(ids).not.toContain('pet-u1-df');
    expect(ids).not.toContain('pet-u2-df');
  });

  it('按 panel 顺序（header→body→footer）输出，zIndex 升序', () => {
    const positioned = resolveInstances(DEFAULT_SCHEMA, makeContext());
    const panels = positioned.map((item) => item.panel);

    expect(panels.indexOf('header')).toBeLessThan(panels.indexOf('body'));
    expect(panels.indexOf('body')).toBeLessThan(panels.indexOf('footer'));
  });

  it('single+normal 组合包含 date/time/pet/voice/status', () => {
    const positioned = resolveInstances(DEFAULT_SCHEMA, makeContext());
    const components = positioned.map((item) => item.instance.component);

    expect(components).toEqual(
      expect.arrayContaining(['date', 'status', 'time', 'pet', 'voice']),
    );
    expect(components).not.toContain('countdown');
  });

  it('dual 宠物放大并在 body 垂直居中，focus+single 与 normal+dual 同尺寸', () => {
    const dual = resolveInstances(
      DEFAULT_SCHEMA,
      makeContext({
        layout: 'dual',
        users: [makeUser('user1', 'normal'), makeUser('user2', 'normal')],
      }),
    );
    const focusSingle = resolveInstances(
      DEFAULT_SCHEMA,
      makeContext({ mode: 'focus', users: [makeUser('user1', 'focus')] }),
    );

    for (const id of ['pet-u2-dn', 'pet-u1-dn', 'pet-u1-sf']) {
      const pet = [...dual, ...focusSingle].find((item) => item.instance.id === id);
      expect(pet?.rect.width).toBe(240);
      expect(pet?.rect.height).toBe(240);
      expect(pet?.rect.y).toBe(centeredY);
    }
  });

  it('focus 的 countdown 垂直居中，dual 的宠物落在圆环内且盖在环上', () => {
    const focusDual = resolveInstances(
      DEFAULT_SCHEMA,
      makeContext({
        mode: 'focus',
        layout: 'dual',
        users: [makeUser('user1', 'focus'), makeUser('user2', 'normal')],
      }),
    );
    const focusSingle = resolveInstances(
      DEFAULT_SCHEMA,
      makeContext({ mode: 'focus', users: [makeUser('user1', 'focus')] }),
    );
    const ring = focusDual.find((item) => item.instance.id === 'countdown-u1-df');
    const pet = focusDual.find((item) => item.instance.id === 'pet-u1-focus-df');
    const singleRing = focusSingle.find((item) => item.instance.id === 'countdown-u1-sf');

    expect(ring?.rect.y).toBe(centeredY);
    expect(singleRing?.rect.y).toBe(centeredY);
    expect(ring?.rect.width).toBe(240);
    expect(pet?.rect.x).toBeGreaterThan(ring?.rect.x ?? 0);
    expect(pet?.rect.y).toBeGreaterThan(ring?.rect.y ?? 0);
    expect((pet?.rect.x ?? 0) + (pet?.rect.width ?? 0)).toBeLessThan(
      (ring?.rect.x ?? 0) + (ring?.rect.width ?? 0),
    );
    expect((pet?.rect.y ?? 0) + (pet?.rect.height ?? 0)).toBeLessThan(
      (ring?.rect.y ?? 0) + (ring?.rect.height ?? 0),
    );
    expect(pet?.zIndex).toBeGreaterThan(ring?.zIndex ?? 0);
  });
});
