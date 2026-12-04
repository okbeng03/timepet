import { act, render } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('react-konva', () => {
  const Passthrough = ({ children }: { children?: React.ReactNode }) => <div>{children}</div>;
  return {
    Group: Passthrough,
    Rect: () => <i data-testid="rect" />,
    Text: ({ text }: { text?: string }) => <span data-testid="konva-text">{text}</span>,
  };
});

import { PetComponent, petFrame } from '../src/components/pet';
import { VoiceComponent } from '../src/components/voice';
import { DEFAULT_THEME } from '../src/schema/default_theme';
import type { ComponentRenderProps } from '../src/schema/registry';
import type { RenderContext, UserContext } from '../src/schema/render_context';
import { deriveLayout, deriveMode, useRuntimeStore } from '../src/state/runtime_store';
import type { PetState, StateSnapshot } from '../src/state/runtime_store';

const theme = DEFAULT_THEME.tokens;

const SNAPSHOT: StateSnapshot = {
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
  server_time: '2026-11-09T09:00:00+00:00',
  ui: { mode: 'normal', layout: 'single' },
};

function makeProps(): ComponentRenderProps {
  const state = useRuntimeStore.getState();
  const user = state.users[0]!;
  const userContext: UserContext = {
    userId: user.userId,
    userState: 'normal',
    petState: user.petState,
    level: user.level,
    pointsTotal: user.pointsTotal,
    wakeWord: user.wakeWord,
    voice: { phase: user.voicePhase, text: user.voiceText },
    countdown: null,
    pomodoro: null,
    usageLimit: user.usageLimit,
    status: user.status,
  };
  const context: RenderContext = {
    mode: deriveMode(state.users),
    layout: deriveLayout(state.users),
    activeUserId: state.activeUserId,
    users: [userContext],
    transition: null,
    theme,
  };
  return {
    instance: { id: 'inst-1', component: 'pet', bounds: [0, 0, 320, 240] },
    context,
    user: userContext,
    width: 320,
    height: 240,
    theme,
  };
}

describe('WS 驱动宠物与语音状态（T046）', () => {
  beforeEach(() => {
    useRuntimeStore.getState().reset();
  });

  it('用 /api/state 快照建立后端 user_id 到 user1/user2 的映射', () => {
    act(() => {
      useRuntimeStore.getState().hydrate(SNAPSHOT);
    });

    const state = useRuntimeStore.getState();
    expect(state.users).toHaveLength(1);
    expect(state.users[0]!.userId).toBe('user1');
    expect(state.activeUserId).toBe('user1');
  });

  it('pet_state 事件驱动六态迁移并切换活动用户', () => {
    act(() => {
      useRuntimeStore.getState().hydrate(SNAPSHOT);
    });
    const states: PetState[] = ['listening', 'thinking', 'speaking', 'happy', 'sad', 'idle'];

    for (const petState of states) {
      act(() => {
        useRuntimeStore
          .getState()
          .applyEvent('pet_state', { user_id: 'uuid-a', state: petState, context: {} });
      });
      expect(useRuntimeStore.getState().users[0]!.petState).toBe(petState);
      expect(useRuntimeStore.getState().activeUserId).toBe('user1');
    }

    const frames = new Set(states.slice(0, 5).map((state) => JSON.stringify(petFrame(state, 0))));
    expect(frames.size).toBeGreaterThan(1);
  });

  it('未知状态与未映射用户被忽略，不破坏界面', () => {
    act(() => {
      useRuntimeStore.getState().hydrate(SNAPSHOT);
      useRuntimeStore.getState().applyEvent('pet_state', { user_id: 'uuid-a', state: 'dancing' });
      useRuntimeStore.getState().applyEvent('pet_state', { user_id: 'unknown', state: 'thinking' });
    });

    expect(useRuntimeStore.getState().users[0]!.petState).toBe('idle');
  });

  it('voice_text 事件更新语音阶段与文本，并在 voice 组件展示', () => {
    act(() => {
      useRuntimeStore.getState().hydrate(SNAPSHOT);
      useRuntimeStore
        .getState()
        .applyEvent('voice_text', { user_id: 'uuid-a', phase: 'thinking', text: '我想一想…' });
    });
    expect(useRuntimeStore.getState().users[0]!.voicePhase).toBe('thinking');
    expect(useRuntimeStore.getState().users[0]!.voiceText).toBe('我想一想…');

    const { getByTestId, rerender } = render(<VoiceComponent {...makeProps()} />);
    expect(getByTestId('konva-text').textContent).toBe('我想一想…');

    act(() => {
      useRuntimeStore
        .getState()
        .applyEvent('voice_text', { user_id: 'uuid-a', phase: 'speaking', text: '你好，小美！' });
    });
    rerender(<VoiceComponent {...makeProps()} />);
    expect(getByTestId('konva-text').textContent).toBe('你好，小美！');
  });

  it('pet 组件按 store 中的状态渲染', () => {
    act(() => {
      useRuntimeStore.getState().hydrate(SNAPSHOT);
      useRuntimeStore.getState().applyEvent('pet_state', { user_id: 'uuid-a', state: 'happy' });
    });

    const { getAllByTestId } = render(<PetComponent {...makeProps()} />);
    expect(getAllByTestId('rect').length).toBeGreaterThan(0);
  });

  it('pomodoro_stopped 清除前端番茄状态', () => {
    act(() => {
      useRuntimeStore.getState().hydrate(SNAPSHOT);
      useRuntimeStore.getState().applyEvent('pomodoro', {
        user_id: 'uuid-a',
        pomodoro_session_id: 'pomo-1',
        phase: 'focus',
        remaining_seconds: 1500,
        round: 1,
      });
    });
    expect(useRuntimeStore.getState().users[0]!.pomodoro?.phase).toBe('focus');

    act(() => {
      useRuntimeStore.getState().applyEvent('pomodoro_stopped', {
        user_id: 'uuid-a',
        pomodoro_session_id: 'pomo-1',
        rounds_completed: 0,
      });
    });
    expect(useRuntimeStore.getState().users[0]!.pomodoro).toBeNull();
  });

  it('alarm_fired 与 alarm_cleared 同步响铃状态', () => {
    act(() => {
      useRuntimeStore.getState().hydrate(SNAPSHOT);
      useRuntimeStore
        .getState()
        .applyEvent('alarm_fired', { user_id: 'uuid-a', alarm_id: 'alarm-1' });
    });
    expect(useRuntimeStore.getState().users[0]!.ringingAlarmId).toBe('alarm-1');

    act(() => {
      useRuntimeStore
        .getState()
        .applyEvent('alarm_cleared', { user_id: 'uuid-a', alarm_id: 'alarm-1' });
    });
    expect(useRuntimeStore.getState().users[0]!.ringingAlarmId).toBeNull();
  });
});
