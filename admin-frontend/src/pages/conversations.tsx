import { Button, Descriptions, Drawer, Table, Tag, Tooltip, Typography, message } from 'antd';
import { useEffect, useState } from 'react';

import { adminGet } from '../services/http';

interface LlmRecord {
  id: string;
  device_record_id: string;
  capability: string;
  model: string;
  prompt_summary: string;
  response_summary: string;
  safety_verdict: string;
  evaluation: Record<string, unknown> | null;
}

interface Turn {
  id: string;
  role: string;
  text: string;
  raw_text: string | null;
  intent: string | null;
  capability: string | null;
  slots: Record<string, unknown>;
  source: string;
  matched_phrase: string | null;
  verdict: string | null;
  failed: boolean;
  latency_ms: number;
  occurred_at: string | null;
  llm_record: LlmRecord | null;
}

interface Conversation {
  id: string;
  user_id: string;
  topic: string;
  status: string;
  close_reason: string | null;
  summary: string | null;
  started_at: string | null;
  last_interaction_at: string | null;
  turn_count: number;
}

interface ConversationDetail extends Conversation {
  turns: Turn[];
}

const SOURCE_LABELS: Record<string, string> = {
  wake: '唤醒',
  follow_up: '续接',
  api: '接口',
};

function sourceTag(source: string) {
  const color = source === 'wake' ? 'blue' : source === 'follow_up' ? 'green' : 'default';
  return <Tag color={color}>{SOURCE_LABELS[source] ?? source}</Tag>;
}

export default function ConversationsPage() {
  const [rows, setRows] = useState<Conversation[]>([]);
  const [detail, setDetail] = useState<ConversationDetail | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    void adminGet<Conversation[]>('/conversations').then(setRows);
  }, []);

  async function openDetail(id: string) {
    try {
      const data = await adminGet<ConversationDetail>(
        `/conversations/${encodeURIComponent(id)}`,
      );
      setDetail(data);
      setOpen(true);
    } catch {
      void message.error('加载会话详情失败');
    }
  }

  return (
    <div>
      <h2>对话记录</h2>
      <Typography.Text type="secondary">
        按会话查看每一轮对话的意图、来源与关联的 LLM 调用记录。
      </Typography.Text>
      <Table
        rowKey="id"
        dataSource={rows}
        pagination={false}
        style={{ marginTop: 16 }}
        columns={[
          { title: '用户', dataIndex: 'user_id', width: 120 },
          { title: '话题', dataIndex: 'topic', width: 100 },
          {
            title: '状态',
            dataIndex: 'status',
            width: 100,
            render: (value: string) => (
              <Tag color={value === 'closed' ? 'default' : 'processing'}>
                {value === 'closed' ? '已结束' : '进行中'}
              </Tag>
            ),
          },
          { title: '轮次', dataIndex: 'turn_count', width: 80 },
          { title: '最后交互', dataIndex: 'last_interaction_at', width: 190 },
          {
            title: '摘要',
            dataIndex: 'summary',
            ellipsis: true,
            render: (value: string | null) => value ?? '-',
          },
          {
            title: '操作',
            key: 'action',
            width: 90,
            render: (_value: unknown, row: Conversation) => (
              <Button type="link" onClick={() => void openDetail(row.id)}>
                查看
              </Button>
            ),
          },
        ]}
      />

      <Drawer
        title="会话详情"
        open={open}
        onClose={() => setOpen(false)}
        width={960}
        destroyOnHidden
      >
        {detail !== null && (
          <>
            <Descriptions
              bordered
              size="small"
              column={2}
              items={[
                { key: 'user', label: '用户', children: detail.user_id },
                { key: 'topic', label: '话题', children: detail.topic },
                { key: 'started', label: '开始时间', children: detail.started_at ?? '-' },
                {
                  key: 'last',
                  label: '最后交互',
                  children: detail.last_interaction_at ?? '-',
                },
                {
                  key: 'status',
                  label: '状态',
                  children: detail.close_reason
                    ? `已结束（${detail.close_reason}）`
                    : detail.status,
                },
                { key: 'turns', label: '轮次', children: detail.turn_count },
                {
                  key: 'summary',
                  label: '会话摘要',
                  span: 2,
                  children: detail.summary ?? '-',
                },
              ]}
            />
            <Table
              rowKey="id"
              dataSource={detail.turns}
              pagination={false}
              size="small"
              style={{ marginTop: 16 }}
              columns={[
                {
                  title: '时间',
                  dataIndex: 'occurred_at',
                  width: 180,
                  render: (value: string | null) => value ?? '-',
                },
                {
                  title: '角色',
                  dataIndex: 'role',
                  width: 80,
                  render: (value: string) => (value === 'user' ? '用户' : 'TimePet'),
                },
                {
                  title: '来源',
                  dataIndex: 'source',
                  width: 90,
                  render: (value: string) => sourceTag(value),
                },
                {
                  title: '意图',
                  dataIndex: 'intent',
                  width: 120,
                  render: (value: string | null) => value ?? '-',
                },
                {
                  title: '内容',
                  dataIndex: 'text',
                  ellipsis: true,
                  render: (value: string, row: Turn) => (
                    <Tooltip title={row.raw_text ?? value}>{value}</Tooltip>
                  ),
                },
                {
                  title: 'LLM 记录',
                  dataIndex: 'llm_record',
                  width: 180,
                  render: (value: LlmRecord | null) =>
                    value === null ? (
                      '-'
                    ) : (
                      <Tooltip
                        title={`${value.prompt_summary}\n→ ${value.response_summary}`}
                      >
                        <span>
                          {value.model || value.capability} · {value.safety_verdict}
                        </span>
                      </Tooltip>
                    ),
                },
                {
                  title: '耗时',
                  dataIndex: 'latency_ms',
                  width: 80,
                  render: (value: number) => `${value}ms`,
                },
              ]}
            />
          </>
        )}
      </Drawer>
    </div>
  );
}
