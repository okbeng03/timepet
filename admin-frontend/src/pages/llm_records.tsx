import { Button, Table, message } from 'antd';
import { useEffect, useState } from 'react';

import { adminGet, adminPost } from '../services/http';

interface LlmRow {
  id: string;
  capability: string;
  model: string;
  safety_verdict: string;
}

export default function LlmRecordsPage() {
  const [records, setRecords] = useState<LlmRow[]>([]);

  useEffect(() => {
    void adminGet<LlmRow[]>('/llm-records').then(setRecords);
  }, []);

  async function annotate(id: string) {
    await adminPost(`/llm-records/${id}/annotate`, { label: 'good', note: '合适' });
    void message.success('已标注并沉淀样例');
  }

  return (
    <div>
      <h2>LLM 调用记录</h2>
      <Table
        rowKey="id"
        dataSource={records}
        pagination={false}
        columns={[
          { title: '能力', dataIndex: 'capability' },
          { title: '模型', dataIndex: 'model' },
          { title: '安全结论', dataIndex: 'safety_verdict' },
          {
            title: '操作',
            key: 'action',
            render: (_value: unknown, row: LlmRow) => (
              <Button onClick={() => void annotate(row.id)}>标注为样例</Button>
            ),
          },
        ]}
      />
    </div>
  );
}
