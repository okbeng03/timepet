import { act } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';

import { useChatStore } from '../src/state/chat_store';

describe('chat 状态与流式播报（T083）', () => {
  beforeEach(() => {
    act(() => useChatStore.getState().reset());
  });

  it('thinking 提示经分片进入 speaking，完成后回到 idle', () => {
    act(() => useChatStore.getState().start());
    expect(useChatStore.getState().phase).toBe('thinking');

    act(() => useChatStore.getState().push('天空'));
    act(() => useChatStore.getState().push('是蓝色的'));
    expect(useChatStore.getState().phase).toBe('speaking');
    expect(useChatStore.getState().text).toBe('天空是蓝色的');

    act(() => useChatStore.getState().finish('pass'));
    expect(useChatStore.getState().phase).toBe('idle');
    expect(useChatStore.getState().verdict).toBe('pass');
  });

  it('播报期打断进入二次确认；取消继续播报，确认则停止', () => {
    act(() => useChatStore.getState().start());
    act(() => useChatStore.getState().push('我正在讲一个很长的故事'));

    act(() => useChatStore.getState().requestInterrupt());
    expect(useChatStore.getState().phase).toBe('confirm_interrupt');

    act(() => useChatStore.getState().cancelInterrupt());
    expect(useChatStore.getState().phase).toBe('speaking');

    act(() => useChatStore.getState().requestInterrupt());
    act(() => useChatStore.getState().confirmInterrupt());
    expect(useChatStore.getState().phase).toBe('idle');
    expect(useChatStore.getState().interrupted).toBe(true);
  });

  it('blocked 结果不下发播报文本', () => {
    act(() => useChatStore.getState().start());
    act(() => useChatStore.getState().finish('blocked', '这个话题我们换个说法吧'));
    expect(useChatStore.getState().text).toBe('这个话题我们换个说法吧');
    expect(useChatStore.getState().verdict).toBe('blocked');
  });

  it('限额事件设置收尾引导态', () => {
    act(() => useChatStore.getState().setLimitReached(true));
    expect(useChatStore.getState().limitReached).toBe(true);
    act(() => useChatStore.getState().reset());
    expect(useChatStore.getState().limitReached).toBe(false);
  });
});
