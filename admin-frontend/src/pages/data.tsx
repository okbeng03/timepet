import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Drawer,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
} from 'antd';
import type { TableProps } from 'antd';
import { useCallback, useEffect, useMemo, useState } from 'react';

import { adminDelete, adminGet, adminPost, adminPut } from '../services/http';

interface DomainUser {
  id: string;
  name: string;
  points_total: number;
  level: number;
  active: boolean;
}

interface TaskRow {
  id: string;
  name: string;
  status: string;
  status_label: string;
  start_at: string | null;
  duration_minutes: number;
  points_value: number;
  earned_points: number;
  execution_mode: string;
  parent_task_id: string | null;
  remark: Record<string, unknown> | null;
  is_early: boolean;
  is_delayed: boolean;
  created_at: string;
  updated_at: string;
  modified_by: string;
  row_version: number;
}

interface AlarmRow {
  id: string;
  trigger_time: string;
  repeat_rule: string;
  enabled: boolean;
  next_trigger_at: string | null;
  updated_at: string;
  modified_by: string;
  row_version: number;
}

interface PointRecord {
  id: string;
  task_id: string | null;
  task_name: string;
  delta: number;
  reason: string;
  reason_label: string;
  balance_after: number;
  created_at: string;
  modified_by: string;
}

interface PointGroup {
  task_id: string | null;
  task_name: string;
  total_delta: number;
  record_count: number;
  reasons: Record<string, number>;
  last_at: string | null;
}

interface PointsData {
  points_total: number;
  level: number;
  groups: PointGroup[];
  records: PointRecord[];
}

interface AdviceRow {
  bucket: string;
  total: number;
  completed: number;
  cancelled: number;
  extended: number;
  early: number;
  completion_rate: number;
  cancel_rate: number;
  delay_rate: number;
  early_rate: number;
}

interface TaskStats {
  total: number;
  completed: number;
  cancelled: number;
  extended: number;
  unfinished: number;
  early: number;
  completion_rate: number;
  cancel_rate: number;
  delay_rate: number;
  early_rate: number;
  advice: AdviceRow[];
}

interface TaskFormValues {
  name: string;
  duration_minutes: number;
  start_at: string;
  execution_mode: string;
  reason: string;
}

type ActionKind = 'cancel_task' | 'delete_task' | 'toggle_alarm' | 'delete_alarm';

interface PendingAction {
  kind: ActionKind;
  id: string;
  title: string;
  defaultReason: string;
  enabled?: boolean;
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '操作失败，请重试';
}

function percent(value: number): string {
  return `${(value * 100).toFixed(0)}%`;
}

const STATUS_COLORS: Record<string, string> = {
  completed: 'green',
  cancelled: 'default',
  extended: 'orange',
  in_progress: 'blue',
  time_ended: 'volcano',
  ended_unconfirmed: 'gold',
};

function AdviceText({ stats, minutes }: { stats: TaskStats | null; minutes: number }) {
  const advice = useMemo(() => {
    if (!stats || !minutes) return null;
    return (
      stats.advice.find((row) => {
        if (minutes <= 15) return row.bucket === '≤15 分钟';
        if (minutes <= 30) return row.bucket === '16–30 分钟';
        if (minutes <= 45) return row.bucket === '31–45 分钟';
        if (minutes <= 60) return row.bucket === '46–60 分钟';
        return row.bucket === '>60 分钟';
      }) ?? null
    );
  }, [stats, minutes]);

  if (!advice) return null;
  return (
    <Alert
      type={advice.delay_rate > 0.4 ? 'warning' : 'info'}
      showIcon
      message={`该用户 ${advice.bucket}任务的经验：完成率 ${percent(advice.completion_rate)}，延期率 ${percent(advice.delay_rate)}，提前完成率 ${percent(advice.early_rate)}`}
      description={
        advice.delay_rate > 0.4
          ? '这段时间经常延期，建议拆成番茄钟或缩短时长后再逐步加长。'
          : '可以参考历史完成情况设置本次任务时长。'
      }
    />
  );
}

export default function DataPage() {
  const [users, setUsers] = useState<DomainUser[]>([]);
  const [userId, setUserId] = useState('');
  const [tasks, setTasks] = useState<TaskRow[]>([]);
  const [alarms, setAlarms] = useState<AlarmRow[]>([]);
  const [points, setPoints] = useState<PointsData | null>(null);
  const [stats, setStats] = useState<TaskStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [detailTask, setDetailTask] = useState<TaskRow | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [actionReason, setActionReason] = useState('');
  const [adjustRecord, setAdjustRecord] = useState<PointRecord | null>(null);
  const [adjustDelta, setAdjustDelta] = useState(0);
  const [adjustReason, setAdjustReason] = useState('核对后修正');
  const [form] = Form.useForm<TaskFormValues>();
  const duration = Form.useWatch('duration_minutes', form);

  const loadUsers = useCallback(async () => {
    const list = await adminGet<DomainUser[]>('/data/ops/users');
    setUsers(list);
    setUserId((current) => (current && list.some((u) => u.id === current) ? current : list[0]?.id ?? ''));
  }, []);

  const reload = useCallback(async (id: string) => {
    if (!id) return;
    setLoading(true);
    try {
      const [taskList, alarmList, pointData, statsData] = await Promise.all([
        adminGet<TaskRow[]>('/data/ops/tasks', { params: { user_id: id } }),
        adminGet<AlarmRow[]>('/data/ops/alarms', { params: { user_id: id } }),
        adminGet<PointsData>('/data/ops/points', { params: { user_id: id } }),
        adminGet<TaskStats>('/data/ops/task-stats', { params: { user_id: id } }),
      ]);
      setTasks(taskList);
      setAlarms(alarmList);
      setPoints(pointData);
      setStats(statsData);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUsers().catch((error: unknown) => void message.error(errorMessage(error)));
  }, [loadUsers]);

  useEffect(() => {
    if (userId) {
      void reload(userId).catch((error: unknown) => void message.error(errorMessage(error)));
    }
  }, [userId, reload]);

  const runAction = async () => {
    if (!pendingAction) return;
    setSubmitting(true);
    try {
      const reason = actionReason.trim() || pendingAction.defaultReason;
      const { kind, id } = pendingAction;
      if (kind === 'cancel_task') {
        await adminPost(`/data/ops/tasks/${id}/cancel`, { reason });
      } else if (kind === 'delete_task') {
        await adminDelete(`/data/ops/tasks/${id}`, { params: { reason } });
      } else if (kind === 'toggle_alarm') {
        await adminPut(`/data/ops/alarms/${id}`, { enabled: pendingAction.enabled ?? false, reason });
      } else {
        await adminDelete(`/data/ops/alarms/${id}`, { params: { reason } });
      }
      message.success('操作已生效');
      setPendingAction(null);
      await reload(userId);
    } catch (error: unknown) {
      void message.error(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  };

  const submitCreate = async (values: TaskFormValues) => {
    setSubmitting(true);
    try {
      await adminPost('/data/ops/tasks', {
        user_id: userId,
        name: values.name,
        duration_minutes: values.duration_minutes,
        start_at: new Date(values.start_at).toISOString(),
        execution_mode: values.execution_mode,
        reason: values.reason || '后台创建任务',
      });
      message.success('任务已创建');
      setCreateOpen(false);
      form.resetFields();
      await reload(userId);
    } catch (error: unknown) {
      void message.error(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  };

  const submitAdjust = async () => {
    if (!adjustRecord) return;
    setSubmitting(true);
    try {
      await adminPut(`/data/ops/points/records/${adjustRecord.id}`, {
        delta: adjustDelta,
        reason: adjustReason || '核对后修正',
      });
      message.success('积分已按补偿记录修正');
      setAdjustRecord(null);
      await reload(userId);
    } catch (error: unknown) {
      void message.error(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  };

  const taskColumns: TableProps<TaskRow>['columns'] = [
    { title: '任务', dataIndex: 'name', key: 'name' },
    {
      title: '状态',
      dataIndex: 'status_label',
      key: 'status',
      render: (value: string, row) => (
        <Tag color={STATUS_COLORS[row.status] ?? 'blue'}>{value}</Tag>
      ),
    },
    {
      title: '计划时间',
      dataIndex: 'start_at',
      key: 'start_at',
      render: (value: string | null) => (value ? new Date(value).toLocaleString() : '--'),
    },
    { title: '时长', dataIndex: 'duration_minutes', key: 'duration_minutes', render: (v: number) => `${v} 分钟` },
    {
      title: '积分',
      key: 'points',
      render: (_: unknown, row) => `${row.earned_points} / ${row.points_value}`,
    },
    {
      title: '标记',
      key: 'flags',
      render: (_: unknown, row) => (
        <Space size={4}>
          {row.is_early && <Tag color="green">提前完成</Tag>}
          {row.is_delayed && <Tag color="orange">延期</Tag>}
          {row.execution_mode === 'pomodoro' && <Tag>番茄钟</Tag>}
        </Space>
      ),
    },
    { title: '修改人', dataIndex: 'modified_by', key: 'modified_by' },
    {
      title: '版本',
      dataIndex: 'row_version',
      key: 'row_version',
      render: (v: number) => `v${v}`,
    },
    {
      title: '操作',
      key: 'actions',
      render: (_: unknown, row) => (
        <Space size={4}>
          <Button size="small" onClick={() => setDetailTask(row)}>
            详情
          </Button>
          <Popconfirm
            title="取消这个任务？"
            description="会按设备端规则结算参与分，并记录操作人。"
            onConfirm={() => {
              setActionReason('孩子求助，后台取消');
              setPendingAction({
                kind: 'cancel_task',
                id: row.id,
                title: `取消任务：${row.name}`,
                defaultReason: '孩子求助，后台取消',
              });
            }}
          >
            <Button size="small" danger disabled={['completed', 'cancelled', 'extended', 'rescheduled'].includes(row.status)}>
              取消
            </Button>
          </Popconfirm>
          <Popconfirm
            title="删除这个任务？"
            description="软删除，历史积分与统计仍保留。"
            onConfirm={() => {
              setActionReason('后台清理任务');
              setPendingAction({
                kind: 'delete_task',
                id: row.id,
                title: `删除任务：${row.name}`,
                defaultReason: '后台清理任务',
              });
            }}
          >
            <Button size="small" danger>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const alarmColumns: TableProps<AlarmRow>['columns'] = [
    { title: '时间', dataIndex: 'trigger_time', key: 'trigger_time' },
    { title: '重复', dataIndex: 'repeat_rule', key: 'repeat_rule' },
    {
      title: '启用',
      dataIndex: 'enabled',
      key: 'enabled',
      render: (value: boolean) => (
        <Tag color={value ? 'green' : 'default'}>{value ? '启用' : '已停用'}</Tag>
      ),
    },
    {
      title: '下次触发',
      dataIndex: 'next_trigger_at',
      key: 'next_trigger_at',
      render: (value: string | null) => (value ? new Date(value).toLocaleString() : '--'),
    },
    { title: '修改人', dataIndex: 'modified_by', key: 'modified_by' },
    {
      title: '操作',
      key: 'actions',
      render: (_: unknown, row) => (
        <Space size={4}>
          <Button
            size="small"
            onClick={() => {
              setActionReason('后台调整闹钟');
              setPendingAction({
                kind: 'toggle_alarm',
                id: row.id,
                title: `${row.enabled ? '停用' : '启用'}闹钟 ${row.trigger_time}`,
                defaultReason: '后台调整闹钟',
                enabled: !row.enabled,
              });
            }}
          >
            {row.enabled ? '停用' : '启用'}
          </Button>
          <Popconfirm
            title="删除这个闹钟？"
            onConfirm={() => {
              setActionReason('后台删除闹钟');
              setPendingAction({
                kind: 'delete_alarm',
                id: row.id,
                title: `删除闹钟 ${row.trigger_time}`,
                defaultReason: '后台删除闹钟',
              });
            }}
          >
            <Button size="small" danger>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const expandedPoints = (group: PointGroup) => (
    <Table<PointRecord>
      size="small"
      rowKey="id"
      pagination={false}
      dataSource={(points?.records ?? []).filter((record) => record.task_id === group.task_id)}
      columns={[
        { title: '原因', dataIndex: 'reason_label', key: 'reason_label' },
        {
          title: '积分',
          dataIndex: 'delta',
          key: 'delta',
          render: (value: number) => `${value > 0 ? '+' : ''}${value}`,
        },
        { title: '余额', dataIndex: 'balance_after', key: 'balance_after' },
        {
          title: '时间',
          dataIndex: 'created_at',
          key: 'created_at',
          render: (value: string) => new Date(value).toLocaleString(),
        },
        { title: '修改人', dataIndex: 'modified_by', key: 'modified_by' },
        {
          title: '操作',
          key: 'actions',
          render: (_: unknown, record) => (
            <Button
              size="small"
              onClick={() => {
                setAdjustRecord(record);
                setAdjustDelta(record.delta);
              }}
            >
              修改积分
            </Button>
          ),
        },
      ]}
    />
  );

  const pointColumns: TableProps<PointGroup>['columns'] = [
    { title: '关联任务', dataIndex: 'task_name', key: 'task_name' },
    {
      title: '合计积分',
      dataIndex: 'total_delta',
      key: 'total_delta',
      render: (value: number) => `${value > 0 ? '+' : ''}${value}`,
    },
    { title: '记录数', dataIndex: 'record_count', key: 'record_count' },
    {
      title: '构成',
      dataIndex: 'reasons',
      key: 'reasons',
      render: (reasons: Record<string, number>) =>
        Object.entries(reasons)
          .map(([reason, delta]) => `${reason} ${delta > 0 ? '+' : ''}${delta}`)
          .join('，'),
    },
    {
      title: '最近时间',
      dataIndex: 'last_at',
      key: 'last_at',
      render: (value: string | null) => (value ? new Date(value).toLocaleString() : '--'),
    },
  ];

  return (
    <div>
      <Space direction="vertical" size="middle" style={{ width: '100%' }}>
        <Row align="middle" gutter={16}>
          <Col>
            <Typography.Title level={4} style={{ margin: 0 }}>
              任务与闹钟
            </Typography.Title>
          </Col>
          <Col>
            <Select
              style={{ width: 220 }}
              value={userId || undefined}
              placeholder="选择用户"
              onChange={(value) => setUserId(value)}
              options={users.map((user) => ({
                value: user.id,
                label: `${user.name}（Lv.${user.level} / ${user.points_total} 分）`,
              }))}
            />
          </Col>
          <Col>
            <Button onClick={() => void reload(userId).catch((e: unknown) => void message.error(errorMessage(e)))}>
              刷新
            </Button>
          </Col>
          <Col>
            <Button type="primary" disabled={!userId} onClick={() => setCreateOpen(true)}>
              新建任务
            </Button>
          </Col>
        </Row>

        <Row gutter={16}>
          <Col span={4}><Card><Statistic title="任务总数" value={stats?.total ?? 0} /></Card></Col>
          <Col span={4}><Card><Statistic title="完成率" value={stats ? percent(stats.completion_rate) : '--'} /></Card></Col>
          <Col span={4}><Card><Statistic title="取消率" value={stats ? percent(stats.cancel_rate) : '--'} /></Card></Col>
          <Col span={4}><Card><Statistic title="延期率" value={stats ? percent(stats.delay_rate) : '--'} /></Card></Col>
          <Col span={4}><Card><Statistic title="提前完成" value={stats?.early ?? 0} /></Card></Col>
          <Col span={4}><Card><Statistic title="当前积分" value={points?.points_total ?? 0} /></Card></Col>
        </Row>

        {stats && stats.advice.length > 0 && (
          <Alert
            type="info"
            showIcon
            message="创建任务建议"
            description={stats.advice
              .map((row) => `${row.bucket}：完成 ${percent(row.completion_rate)} / 延期 ${percent(row.delay_rate)} / 提前 ${percent(row.early_rate)}`)
              .join('；')}
          />
        )}

        <Tabs
          items={[
            {
              key: 'tasks',
              label: `任务（${tasks.length}）`,
              children: (
                <Table<TaskRow>
                  rowKey="id"
                  loading={loading}
                  dataSource={tasks}
                  columns={taskColumns}
                  pagination={{ pageSize: 10 }}
                />
              ),
            },
            {
              key: 'alarms',
              label: `闹钟（${alarms.length}）`,
              children: (
                <Table<AlarmRow>
                  rowKey="id"
                  loading={loading}
                  dataSource={alarms}
                  columns={alarmColumns}
                  pagination={{ pageSize: 10 }}
                />
              ),
            },
            {
              key: 'points',
              label: `积分（${points?.records.length ?? 0} 条）`,
              children: (
                <Table<PointGroup>
                  rowKey={(row) => row.task_id ?? 'manual'}
                  loading={loading}
                  dataSource={points?.groups ?? []}
                  columns={pointColumns}
                  expandable={{ expandedRowRender: (row) => expandedPoints(row) }}
                  pagination={{ pageSize: 10 }}
                />
              ),
            },
          ]}
        />
      </Space>

      <Drawer
        open={detailTask !== null}
        title={detailTask?.name ?? '任务详情'}
        width={520}
        onClose={() => setDetailTask(null)}
      >
        {detailTask && (
          <Descriptions
            column={1}
            bordered
            items={[
              { key: 'status', label: '状态', children: detailTask.status_label },
              { key: 'start', label: '计划时间', children: detailTask.start_at ? new Date(detailTask.start_at).toLocaleString() : '--' },
              { key: 'duration', label: '计划时长', children: `${detailTask.duration_minutes} 分钟` },
              { key: 'mode', label: '执行方式', children: detailTask.execution_mode === 'pomodoro' ? '番茄钟' : '标准' },
              { key: 'points', label: '积分', children: `${detailTask.earned_points} / ${detailTask.points_value}` },
              { key: 'parent', label: '原任务', children: detailTask.parent_task_id ?? '--' },
              { key: 'remark', label: '备注', children: JSON.stringify(detailTask.remark ?? {}) },
              { key: 'modified', label: '修改人', children: detailTask.modified_by },
              { key: 'version', label: '版本', children: `v${detailTask.row_version}` },
            ]}
          />
        )}
      </Drawer>

      <Modal
        open={createOpen}
        title="新建任务"
        okText="创建"
        confirmLoading={submitting}
        onCancel={() => setCreateOpen(false)}
        onOk={() => form.submit()}
      >
        <Form<TaskFormValues>
          form={form}
          layout="vertical"
          initialValues={{ duration_minutes: 25, execution_mode: 'standard', reason: '后台创建任务' }}
          onFinish={(values) => void submitCreate(values)}
        >
          <Form.Item name="name" label="任务名" rules={[{ required: true }]}>
            <Input maxLength={50} placeholder="例如：写作业" />
          </Form.Item>
          <Form.Item name="duration_minutes" label="时长（分钟）" rules={[{ required: true }]}>
            <InputNumber min={1} max={180} style={{ width: '100%' }} />
          </Form.Item>
          <Form.Item name="start_at" label="计划开始时间" rules={[{ required: true }]}>
            <Input type="datetime-local" />
          </Form.Item>
          <Form.Item name="execution_mode" label="执行方式">
            <Select
              options={[
                { value: 'standard', label: '标准倒计时' },
                { value: 'pomodoro', label: '番茄钟' },
              ]}
            />
          </Form.Item>
          <Form.Item name="reason" label="操作原因">
            <Input />
          </Form.Item>
          <AdviceText stats={stats} minutes={Number(duration ?? 0)} />
        </Form>
      </Modal>

      <Modal
        open={pendingAction !== null}
        title={pendingAction?.title}
        okText="确认"
        confirmLoading={submitting}
        onCancel={() => setPendingAction(null)}
        onOk={() => void runAction()}
      >
        <Typography.Paragraph>该操作会直接写入共享库，设备端立即可见，并写入审计日志。</Typography.Paragraph>
        <Input.TextArea
          value={actionReason}
          onChange={(event) => setActionReason(event.target.value)}
          placeholder="操作原因"
        />
      </Modal>

      <Modal
        open={adjustRecord !== null}
        title={`修改积分：${adjustRecord?.task_name ?? ''}`}
        okText="保存"
        confirmLoading={submitting}
        onCancel={() => setAdjustRecord(null)}
        onOk={() => void submitAdjust()}
      >
        <Typography.Paragraph>
          原记录 {adjustRecord?.delta ?? 0} 分，将以管理员调整记录补偿差额，原流水保留。
        </Typography.Paragraph>
        <Space direction="vertical" style={{ width: '100%' }}>
          <InputNumber
            addonBefore="目标积分"
            value={adjustDelta}
            onChange={(value) => setAdjustDelta(Number(value ?? 0))}
            style={{ width: '100%' }}
          />
          <Input
            value={adjustReason}
            onChange={(event) => setAdjustReason(event.target.value)}
            placeholder="修改原因"
          />
        </Space>
      </Modal>
    </div>
  );
}
