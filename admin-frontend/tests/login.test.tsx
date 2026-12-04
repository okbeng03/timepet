import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import LoginPage from '../src/pages/login';
import App from '../src/App';
import { clearToken, setToken } from '../src/services/http';

vi.mock('../src/services/auth', () => ({
  login: vi.fn().mockResolvedValue({ access_token: 'token', role: 'admin' }),
  fetchMe: vi.fn().mockResolvedValue({ username: 'parent', role: 'admin' }),
}));

beforeEach(() => {
  window.localStorage.clear();
  window.history.replaceState({}, '', '/');
});

// Ant Design 会在两个汉字之间插入空格（“登 录”），这里用正则兼容两种渲染。
const loginButtonName = /^登\s*录$/;

describe('登录页', () => {
  it('渲染账号、密码与登录按钮', () => {
    render(
      <MemoryRouter initialEntries={['/login']}>
        <LoginPage />
      </MemoryRouter>,
    );

    expect(screen.getByText('TimePet 管理后台')).toBeInTheDocument();
    expect(screen.getByPlaceholderText('parent')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: loginButtonName })).toBeInTheDocument();
  });
});

describe('鉴权守卫', () => {
  it('未登录访问根路径时跳转登录页', () => {
    clearToken();
    render(<App />);
    expect(screen.getByRole('button', { name: loginButtonName })).toBeInTheDocument();
  });

  it('已登录时进入后台首页', () => {
    setToken('fake-token');
    render(<App />);
    expect(screen.getByText('已登录')).toBeInTheDocument();
  });
});
