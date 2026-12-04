import { act, render } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';

vi.mock('react-konva', () => {
  const Passthrough = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return {
    Group: Passthrough,
    Rect: () => <i data-testid="rect" />,
    Arc: () => <i data-testid="arc" />,
    Line: () => <i data-testid="line" />,
    Text: ({ text }: { text?: string }) => <span data-testid="konva-text">{text}</span>,
  };
});

import { CountdownComponent, countdownZone } from '../../src/components/countdown';
import { StatusComponent } from '../../src/components/status';
import { TimeComponent } from '../../src/components/time';
import { DEFAULT_THEME } from '../../src/schema/default_theme';
import type { ComponentRenderProps } from '../../src/schema/registry';
import type { RenderContext, UserContext } from '../../src/schema/render_context';
import { useRuntimeStore } from '../../src/state/runtime_store';

const theme = DEFAULT_THEME.tokens;

function makeUser(overrides: Partial<UserContext> = {}): UserContext {
  return {
    userId: 'user1',
    userState: 'normal',
    petState: 'idle',
    level: 1,
    pointsTotal: 0,
    wakeWord: '卡皮',
    voice: { phase: 'idle' },
    countdown: null,
    pomodoro: null,
    usageLimit: { reached: false, remaining: 5 },
    status: { hasAlarm: false, pendingTaskCount: 0 },
    ...overrides,
  };
}

function makeProps(overrides: Partial<UserContext> = {}): ComponentRenderProps {
  const user = makeUser(overrides);
  const context: RenderContext = {
    mode: user.countdown?.status === 'running' ? 'focus' : 'normal',
    layout: 'single',
    activeUserId: 'user1',
    users: [user],
    transition: null,
    theme,
  };
  return {
    instance: { id: 'inst-1', component: 'demo', bounds: [0, 0, 320, 240] },
    context,
    user,
    width: 320,
    height: 240,
    theme,
  };
}

describe('真实时间数据渲染（T063）', () => {
  it('time 组件按 HH:mm 渲染', () => {
    const { getAllByTestId } = render(<TimeComponent {...makeProps()} />);
    expect(getAllByTestId('konva-text')[0]?.textContent).toMatch(/^\d{2}:\d{2}$/);
  });

  it('status 组件展示闹钟与今日待办数', () => {
    const { getAllByTestId } = render(
      <StatusComponent {...makeProps({ status: { hasAlarm: true, pendingTaskCount: 3 } })} />,
    );
    const content = getAllByTestId('konva-text')
      .map((node) => node.textContent ?? '')
      .join(' ');
    expect(content).toContain('已设闹钟');
    expect(content).toContain('待办 3');
  });

  it('countdown 组件按剩余比例选择主题四档阈值', () => {
    const user = makeUser({
      countdown: {
        totalSeconds: 600,
        remainingSeconds: 300,
        status: 'running',
      },
    });
    const { getAllByTestId } = render(<CountdownComponent {...makeProps(user)} />);

    expect(getAllByTestId('konva-text')[0]?.textContent).toBe('05:00');
    expect(countdownZone(0.5, theme.countdown)).toBe('blue');
    expect(countdownZone(0.25, theme.countdown)).toBe('green');
    expect(countdownZone(0.1, theme.countdown)).toBe('yellow');
    expect(countdownZone(0.09, theme.countdown)).toBe('red');
  });

  it('番茄工作/休息阶段用 icon 区分', () => {
    const focus = render(
      <CountdownComponent
        {...makeProps({
          countdown: {
            totalSeconds: 1500,
            remainingSeconds: 900,
            status: 'running',
            phase: 'focus',
          },
        })}
      />,
    );
    const focusTexts = focus.getAllByTestId('konva-text').map((node) => node.textContent);
    expect(focusTexts).toContain('🍅');
    focus.unmount();

    const rest = render(
      <CountdownComponent
        {...makeProps({
          countdown: {
            totalSeconds: 300,
            remainingSeconds: 120,
            status: 'running',
            phase: 'break',
          },
        })}
      />,
    );
    const restTexts = rest.getAllByTestId('konva-text').map((node) => node.textContent);
    expect(restTexts).toContain('☕');
    expect(restTexts).not.toEqual(focusTexts);
  });

  it('WS countdown 事件驱动 store 的剩余时间与 focus 模式', () => {
    act(() => {
      useRuntimeStore.getState().reset();
      useRuntimeStore.getState().hydrate({
        active_user_id: 'uuid-a',
        users: [
          {
            user_id: 'uuid-a',
            pet_state: 'idle',
            countdown: null,
            pomodoro: null,
            usage_limit: null,
          },
        ],
        ui: { mode: 'normal', layout: 'single' },
      });
      useRuntimeStore.getState().applyEvent('countdown', {
        user_id: 'uuid-a',
        countdown_id: 'cd-1',
        task_id: 'task-1',
        remaining_seconds: 600,
        total_seconds: 600,
        status: 'running',
      });
    });

    const user = useRuntimeStore.getState().users[0]!;
    expect(user.countdown?.remainingSeconds).toBe(600);
    expect(user.countdown?.status).toBe('running');

    const { getAllByTestId } = render(
      <CountdownComponent
        {...makeProps({
          countdown: {
            totalSeconds: user.countdown!.totalSeconds,
            remainingSeconds: user.countdown!.remainingSeconds,
            status: user.countdown!.status,
            taskId: user.countdown!.taskId,
          },
        })}
      />,
    );
    expect(getAllByTestId('konva-text')[0]?.textContent).toBe('10:00');
  });
});
