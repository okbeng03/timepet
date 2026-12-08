import { Layout, Menu, Typography } from 'antd';
import { BrowserRouter, Link, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';

import ConversationsPage from './pages/conversations';
import DataPage from './pages/data';
import EvalPage from './pages/eval';
import LlmRecordsPage from './pages/llm_records';
import LoginPage from './pages/login';
import ProvidersPage from './pages/providers';
import SyncPage from './pages/sync';
import UiPage from './pages/ui';
import UsersPage from './pages/users';
import { getToken } from './services/http';

function RequireAuth() {
  const location = useLocation();
  if (!getToken()) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return <Outlet />;
}

const NAV_ITEMS = [
  { key: '/', label: <Link to="/">总览</Link> },
  { key: '/users', label: <Link to="/users">用户管理</Link> },
  { key: '/data', label: <Link to="/data">任务与数据</Link> },
  { key: '/llm-records', label: <Link to="/llm-records">LLM 记录</Link> },
  { key: '/conversations', label: <Link to="/conversations">对话记录</Link> },
  { key: '/eval', label: <Link to="/eval">评估与提示词</Link> },
  { key: '/providers', label: <Link to="/providers">Provider</Link> },
  { key: '/ui', label: <Link to="/ui">界面设计器</Link> },
  { key: '/sync', label: <Link to="/sync">同步状态</Link> },
];

function AdminShell() {
  const location = useLocation();
  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Layout.Header style={{ display: 'flex', alignItems: 'center' }}>
        <Typography.Title level={4} style={{ color: '#fff', margin: 0 }}>
          TimePet 管理后台
        </Typography.Title>
      </Layout.Header>
      <Layout>
        <Layout.Sider theme="light">
          <Menu mode="inline" selectedKeys={[location.pathname]} items={NAV_ITEMS} />
        </Layout.Sider>
        <Layout.Content style={{ padding: 24 }}>
          <Outlet />
        </Layout.Content>
      </Layout>
    </Layout>
  );
}

function Overview() {
  return (
    <div>
      <h2>总览</h2>
      <Typography.Text type="secondary">已登录</Typography.Text>
      <p>从左侧选择页面：用户、数据、LLM 评估、界面配置与同步状态。</p>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<RequireAuth />}>
          <Route element={<AdminShell />}>
            <Route path="/" element={<Overview />} />
            <Route path="/users" element={<UsersPage />} />
            <Route path="/data" element={<DataPage />} />
            <Route path="/llm-records" element={<LlmRecordsPage />} />
            <Route path="/conversations" element={<ConversationsPage />} />
            <Route path="/eval" element={<EvalPage />} />
            <Route path="/providers" element={<ProvidersPage />} />
            <Route path="/ui" element={<UiPage />} />
            <Route path="/sync" element={<SyncPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
