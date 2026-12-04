import {
  Button,
  Card,
  Col,
  Form,
  Input,
  Modal,
  Popconfirm,
  Row,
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

interface WakeStats {
  total: number;
  misfire_rate: number;
  miss_rate: number;
}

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
  const [modalOpen, setModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<ManagedUser | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [form] = Form.useForm<UserFormValues>();

  const loadUsers = useCallback(async () => {
    const items = await adminGet<ManagedUser[]>('/users');
    setUsers(items);
    if (items[0]) {
      setStats(await adminGet<WakeStats>(`/data/wake-attempts/stats?user_id=${items[0].id}`));
    } else {
      setStats(null);
    }
  }, []);

  useEffect(() => {
    void loadUsers().catch((error: unknown) => {
      void message.error(errorMessage(error));
    });
  }, [loadUsers]);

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
        <Col span={16}>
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
        <Col span={8}>
          <Card title="唤醒词效果">
            <Statistic title="误唤醒率" value={stats ? `${(stats.misfire_rate * 100).toFixed(0)}%` : '--'} />
            <Statistic title="漏唤醒率" value={stats ? `${(stats.miss_rate * 100).toFixed(0)}%` : '--'} />
            <p>按用户自身唤醒词统计，共 {stats?.total ?? 0} 次尝试。</p>
          </Card>
        </Col>
      </Row>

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
