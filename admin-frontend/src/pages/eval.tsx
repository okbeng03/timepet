import { Button, List, message, Space, Table } from 'antd';
import { useEffect, useState } from 'react';

import { adminGet, adminPost } from '../services/http';

interface EvalCase {
  id: string;
  text: string;
  verdict: string;
}

interface EvalRun {
  id: string;
  status: string;
  total: number;
  done: number;
}

export default function EvalPage() {
  const [cases, setCases] = useState<EvalCase[]>([]);
  const [runs, setRuns] = useState<EvalRun[]>([]);

  useEffect(() => {
    void adminGet<EvalCase[]>('/eval/cases').then(setCases);
    void adminGet<EvalRun[]>('/eval/runs').then(setRuns);
  }, []);

  async function runEval() {
    await adminPost('/eval/run', {});
    void message.success('评估已执行');
  }

  return (
    <div>
      <h2>评估与提示词</h2>
      <Space style={{ marginBottom: 16 }}>
        <Button type="primary" onClick={() => void runEval()}>
          手动执行评估
        </Button>
      </Space>
      <Table
        rowKey="id"
        dataSource={runs}
        pagination={false}
        columns={[
          { title: '任务', dataIndex: 'id' },
          { title: '状态', dataIndex: 'status' },
          { title: '进度', key: 'progress', render: (_v: unknown, row: EvalRun) => `${row.done}/${row.total}` },
        ]}
      />
      <List
        header="回归样例"
        dataSource={cases}
        renderItem={(item) => <List.Item>{`${item.text}（${item.verdict}）`}</List.Item>}
      />
    </div>
  );
}
