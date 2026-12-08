import {
  Button,
  Card,
  Col,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Statistic,
  Switch,
  Table,
  message,
} from 'antd';
import { useCallback, useEffect, useState } from 'react';

import { adminDelete, adminGet, adminPost, adminPut } from '../services/http';

const MAX_ACTIVE_USERS = 2;

interface ManagedUser {
  id: string;
  name: string;
  wake_word: string;
  active: boolean;
}

type WakeFailure = {
  id: string;
  text: string | null;
  similarity: number;
  nearest_wake_word: string | null;
  classification: string | null;
};

type WakeStatsRow = {
  user_id: string;
  total: number;
  wake_total: number;
  success: number;
  success_rate: number;
  ambiguous: number;
  excluded: number;
  misfire_rate: number;
  miss_rate: number;
  no_command_rate: number;
  retry_successes: number;
  retry_rate: number;
  asr_empty_rate: number;
  latency_p50_ms: number | null;
  latency_p95_ms: number | null;
};

interface WakeStats extends WakeStatsRow {
  note: string;
  confusion: Record<string, number>;
  failures: WakeFailure[];
  by_user: WakeStatsRow[];
}

interface WakeConfig {
  similarity_threshold: number;
  classification_enabled: boolean;
}

const CLASSIFICATION_LABELS: Record<string, string> = {
  suspected_miss: '疑似漏唤醒',
  forgotten_wake_word: '疑似忘记唤醒',
  unrelated: '无关说话',
};

interface UserFormValues {
  name: string;
  wake_word: string;
  active: boolean;
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '操作失败，请重试';
}

export default function UsersPage() {
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [stats, setStats] = useState<WakeStats | null>(null);
  const [statsUser, setStatsUser] = useState<string>('');
  const [wakeConfig, setWakeConfig] = useState<WakeConfig | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<ManagedUser | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [form] = Form.useForm<UserFormValues>();

  const loadUsers = useCallback(async () => {
    setUsers(await adminGet<ManagedUser[]>('/users'));
  }, []);

  useEffect(() => {
    void loadUsers().catch((error: unknown) => {
      void message.error(errorMessage(error));
    });
  }, [loadUsers]);

  useEffect(() => {
    if (!wakeConfig) return;
    const query = statsUser ? `?user_id=${encodeURIComponent(statsUser)}` : '';
    void adminGet<WakeStats>(`/data/wake-attempts/stats${query}`)
      .then(setStats)
      .catch((error: unknown) => {
        void message.error(errorMessage(error));
      });
  }, [statsUser, wakeConfig]);

  useEffect(() => {
    void adminGet<WakeConfig>('/data/wake-config')
      .then(setWakeConfig)
      .catch((error: unknown) => {
        void message.error(errorMessage(error));
      });
  }, []);

  async function updateWakeConfig(patch: Partial<WakeConfig>) {
    if (!wakeConfig) return;
    const next = { ...wakeConfig, ...patch };
    setWakeConfig(next);
    try {
      await adminPut('/data/wake-config', next);
      void message.success('唤醒排查配置已保存');
    } catch (error) {
      void message.error(errorMessage(error));
    }
  }

  useEffect(() => {
    if (!modalOpen) {
      return;
    }
    if (editingUser) {
      form.setFieldsValue({
        name: editingUser.name,
        wake_word: editingUser.wake_word,
        active: editingUser.active,
      });
    } else {
      form.resetFields();
      form.setFieldsValue({ active: true });
    }
  }, [editingUser, form, modalOpen]);

  function openCreate() {
    setEditingUser(null);
    setModalOpen(true);
  }

  function openEdit(user: ManagedUser) {
    setEditingUser(user);
    setModalOpen(true);
  }

  async function submit(values: UserFormValues) {
    setSubmitting(true);
    try {
      if (editingUser) {
        await adminPut(`/users/${editingUser.id}`, values);
        void message.success('用户已更新');
      } else {
        await adminPost('/users', { name: values.name, wake_word: values.wake_word });
        void message.success('用户已创建');
      }
      setModalOpen(false);
      await loadUsers();
    } catch (error) {
      void message.error(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  }

  async function remove(user: ManagedUser) {
    try {
      await adminDelete(`/users/${user.id}`);
      void message.success('用户已删除');
      await loadUsers();
    } catch (error) {
      void message.error(errorMessage(error));
    }
  }

  const activeCount = users.filter((user) => user.active).length;

  return (
    <div>
      <Space style={{ marginBottom: 16 }}>
        <h2 style={{ margin: 0 }}>用户管理（启用 {activeCount}/{MAX_ACTIVE_USERS}）</h2>
        <Button
          type="primary"
          onClick={openCreate}
          disabled={activeCount >= MAX_ACTIVE_USERS}
          title={
            activeCount >= MAX_ACTIVE_USERS ? '最多启用 2 个用户，请先停用其他用户' : undefined
          }
        >
          新增用户
        </Button>
      </Space>
      <Row gutter={16}>
        <Col span={24}>
          <Table
            rowKey="id"
            dataSource={users}
            pagination={false}
            columns={[
              { title: '姓名', dataIndex: 'name' },
              { title: '唤醒词', dataIndex: 'wake_word' },
              { title: '状态', dataIndex: 'active', render: (v: boolean) => (v ? '启用' : '停用') },
              {
                title: '操作',
                key: 'action',
                render: (_value: unknown, row: ManagedUser) => (
                  <Space size={0}>
                    <Button type="link" onClick={() => openEdit(row)}>
                      编辑
                    </Button>
                    <Popconfirm
                      title="确认删除该用户？"
                      description="相关任务、闹钟、积分与限额记录会一并删除"
                      okText="删除"
                      cancelText="取消"
                      onConfirm={() => void remove(row)}
                    >
                      <Button type="link" danger>
                        删除
                      </Button>
                    </Popconfirm>
                  </Space>
                ),
              },
            ]}
          />
        </Col>
      </Row>
      <Card
        title="唤醒词效果"
        style={{ marginTop: 16 }}
        extra={
          <Space>
            <span>相似度阈值</span>
            <InputNumber
              size="small"
              min={0}
              max={1}
              step={0.05}
              value={wakeConfig?.similarity_threshold ?? 0.7}
              onChange={(value) => void updateWakeConfig({ similarity_threshold: Number(value) })}
              style={{ width: 80 }}
            />
            <span>定性分类</span>
            <Switch
              size="small"
              checked={wakeConfig?.classification_enabled ?? false}
              onChange={(checked) => void updateWakeConfig({ classification_enabled: checked })}
            />
            <Select
              size="small"
              value={statsUser}
              onChange={setStatsUser}
              style={{ width: 120 }}
              options={[
                { value: '', label: '全部用户' },
                ...users.map((user) => ({ value: user.id, label: user.name })),
              ]}
            />
          </Space>
        }
      >
        <Row gutter={16}>
          <Col span={6}>
            <Statistic
              title="唤醒成功率"
              value={stats ? `${(stats.success_rate * 100).toFixed(0)}%` : '--'}
            />
          </Col>
          <Col span={6}>
            <Statistic
              title="未匹配率"
              value={stats ? `${(stats.miss_rate * 100).toFixed(0)}%` : '--'}
            />
          </Col>
          <Col span={6}>
            <Statistic
              title="误唤醒率"
              value={stats ? `${(stats.misfire_rate * 100).toFixed(0)}%` : '--'}
            />
          </Col>
          <Col span={6}>
            <Statistic
              title="唤醒后无指令率"
              value={stats ? `${(stats.no_command_rate * 100).toFixed(0)}%` : '--'}
            />
          </Col>
        </Row>
        <p style={{ marginTop: 12 }}>
          待机期 {stats?.wake_total ?? 0} 次 / 总 {stats?.total ?? 0} 次；排除连续对话与人在回路{' '}
          {stats?.excluded ?? 0} 次；并发歧义 {stats?.ambiguous ?? 0} 次。重试唤醒{' '}
          {stats?.retry_successes ?? 0} 次（成功率 {((stats?.retry_rate ?? 0) * 100).toFixed(0)}%），
          ASR 空识别率 {((stats?.asr_empty_rate ?? 0) * 100).toFixed(0)}%，响应延迟 P50/P95{' '}
          {stats?.latency_p50_ms ?? '--'}/{stats?.latency_p95_ms ?? '--'} ms。
        </p>
        <p style={{ color: '#999' }}>{stats?.note}</p>
        <Table
          rowKey="user_id"
          size="small"
          pagination={false}
          dataSource={stats?.by_user ?? []}
          columns={[
            {
              title: '用户',
              dataIndex: 'user_id',
              render: (_value: unknown, row: WakeStatsRow) =>
                users.find((user) => user.id === row.user_id)?.name ?? row.user_id,
            },
            { title: '待机期', dataIndex: 'wake_total', width: 80 },
            {
              title: '成功率',
              dataIndex: 'success_rate',
              render: (value: number) => `${(value * 100).toFixed(0)}%`,
            },
            {
              title: '未匹配',
              dataIndex: 'miss_rate',
              render: (value: number) => `${(value * 100).toFixed(0)}%`,
            },
            {
              title: '重试率',
              dataIndex: 'retry_rate',
              render: (value: number) => `${(value * 100).toFixed(0)}%`,
            },
          ]}
        />
        {Object.keys(stats?.confusion ?? {}).length > 0 ? (
          <>
            <h4>唤醒词混淆</h4>
            <Table
              rowKey="pair"
              size="small"
              pagination={false}
              dataSource={Object.entries(stats?.confusion ?? {}).map(([pair, count]) => ({
                pair,
                count,
              }))}
              columns={[
                { title: '词对', dataIndex: 'pair' },
                { title: '并发歧义次数', dataIndex: 'count' },
              ]}
            />
          </>
        ) : null}
        <h4>未匹配样本</h4>
        <Table
          rowKey="id"
          size="small"
          pagination={{ pageSize: 10 }}
          dataSource={stats?.failures ?? []}
          columns={[
            {
              title: '识别文本',
              dataIndex: 'text',
              render: (value: string | null) => value ?? '-',
            },
            {
              title: '相似度',
              dataIndex: 'similarity',
              width: 90,
              render: (value: number) => value.toFixed(2),
            },
            {
              title: '最接近唤醒词',
              dataIndex: 'nearest_wake_word',
              render: (value: string | null) => value ?? '-',
            },
            {
              title: '定性',
              dataIndex: 'classification',
              render: (value: string | null) =>
                value ? (CLASSIFICATION_LABELS[value] ?? value) : '未启用',
            },
          ]}
        />
      </Card>

      <Modal
        open={modalOpen}
        title={editingUser ? '编辑用户' : '新增用户'}
        okText={editingUser ? '保存' : '创建'}
        cancelText="取消"
        confirmLoading={submitting}
        onCancel={() => setModalOpen(false)}
        onOk={() => form.submit()}
      >
        <Form
          form={form}
          layout="vertical"
          initialValues={{ active: true }}
          onFinish={(values) => void submit(values)}
        >
          <Form.Item name="name" label="姓名" rules={[{ required: true, message: '请输入姓名' }]}>
            <Input maxLength={64} placeholder="例如：小满" />
          </Form.Item>
          <Form.Item
            name="wake_word"
            label="唤醒词"
            rules={[{ required: true, min: 2, message: '唤醒词至少 2 个字符' }]}
          >
            <Input maxLength={64} placeholder="例如：满满满" />
          </Form.Item>
          {editingUser ? (
            <Form.Item name="active" label="状态" valuePropName="checked">
              <Switch checkedChildren="启用" unCheckedChildren="停用" />
            </Form.Item>
          ) : null}
        </Form>
      </Modal>
    </div>
  );
}
