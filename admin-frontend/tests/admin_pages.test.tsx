import { render, screen, waitFor } from '@testing-library/react';
import type React from 'react';

class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}
Object.defineProperty(globalThis, 'ResizeObserver', {
  value: ResizeObserverMock,
  writable: true,
});
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';

vi.mock('../src/services/http', () => ({
  adminGet: vi.fn(async (url: string) => {
    if (url.startsWith('/users')) {
      return [{ id: 'u1', name: '小满', wake_word: '满满满', active: true }];
    }
    if (url.startsWith('/llm-records')) {
      return [{ id: 'r1', capability: 'chat', model: 'demo', safety_verdict: 'pass' }];
    }
    if (url.startsWith('/eval/cases')) {
      return [{ id: 'c1', text: '你好', verdict: 'pass' }];
    }
    if (url.startsWith('/eval/runs')) {
      return [];
    }
    if (url.startsWith('/providers')) {
      return [{ id: 'p1', kind: 'llm', provider: 'demo', base_url: 'https://example.com' }];
    }
    if (url.startsWith('/ui/schema')) {
      return { version: 1, definition: { layouts: [] } };
    }
    if (url.startsWith('/ui/themes')) {
      return [{ name: 'default' }];
    }
    if (url.startsWith('/ui/components')) {
      return [{ key: 'pet', level: 1, name: 'pet', path: 'pet' }];
    }
    if (url.startsWith('/data/wake-attempts/stats')) {
      return {
        total: 4,
        success: 2,
        ambiguous: 0,
        misfire_rate: 0.25,
        miss_rate: 0.25,
        note: '未匹配含连续对话、人在回路等，仅供参考',
        by_user: [
          {
            user_id: 'u1',
            total: 4,
            success: 2,
            ambiguous: 0,
            misfire_rate: 0.25,
            miss_rate: 0.25,
          },
        ],
      };
    }
    return [];
  }),
  adminPost: vi.fn(async () => ({})),
  adminPut: vi.fn(async () => ({})),
  adminDelete: vi.fn(async () => ({})),
  getToken: () => 'token',
  setToken: vi.fn(),
  clearToken: vi.fn(),
}));

import DataPage from '../src/pages/data';
import EvalPage from '../src/pages/eval';
import LlmRecordsPage from '../src/pages/llm_records';
import ProvidersPage from '../src/pages/providers';
import SyncPage from '../src/pages/sync';
import UiPage from '../src/pages/ui';
import UsersPage from '../src/pages/users';

function renderPage(node: React.ReactNode) {
  return render(<MemoryRouter>{node}</MemoryRouter>);
}

describe('管理端业务页面（T115）', () => {
  it('用户管理页显示唤醒词效果卡', async () => {
    renderPage(<UsersPage />);
    expect((await screen.findAllByText('小满')).length).toBeGreaterThan(0);
    await waitFor(() => expect(screen.getByText(/误唤醒率/)).toBeTruthy());
    expect(screen.getByText('用户管理（启用 1/2）')).toBeTruthy();
    expect(screen.getByRole('button', { name: '新增用户' })).toBeEnabled();
    expect(screen.getByRole('button', { name: '编辑' })).toBeTruthy();
    expect(screen.getByRole('button', { name: '删除' })).toBeTruthy();
  }, 10_000);

  it('用户管理和界面设计器提供新增入口', async () => {
    renderPage(<UsersPage />);
    renderPage(<UiPage />);
    await waitFor(() => {
      expect(screen.getByRole('button', { name: '新增用户' })).toBeTruthy();
      expect(screen.getByRole('button', { name: '编辑 Schema' })).toBeTruthy();
      expect(screen.getByRole('button', { name: '新增主题' })).toBeTruthy();
      expect(screen.getByRole('button', { name: '新增组件' })).toBeTruthy();
    });
  }, 15_000);

  it('数据/LLM/评估/Provider/设计器/同步页均可渲染', async () => {
    renderPage(<DataPage />);
    renderPage(<LlmRecordsPage />);
    renderPage(<EvalPage />);
    renderPage(<ProvidersPage />);
    renderPage(<UiPage />);
    renderPage(<SyncPage />);
    await waitFor(() => {
      expect(screen.getByText('任务与闹钟')).toBeTruthy();
      expect(screen.getByText('LLM 调用记录')).toBeTruthy();
      expect(screen.getByText('评估与提示词')).toBeTruthy();
      expect(screen.getByText('Provider 与场景路由')).toBeTruthy();
      expect(screen.getByText('界面设计器')).toBeTruthy();
      expect(screen.getByText('同步状态')).toBeTruthy();
    });
  }, 20_000);
});
