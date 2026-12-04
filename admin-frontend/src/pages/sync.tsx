import { Descriptions } from 'antd';
import { useEffect, useState } from 'react';

import { adminGet } from '../services/http';

interface SyncStatus {
  version: number;
  inbox_count: number;
}

export default function SyncPage() {
  const [status, setStatus] = useState<SyncStatus | null>(null);

  useEffect(() => {
    void adminGet<SyncStatus>('/sync/status').then(setStatus);
  }, []);

  return (
    <div>
      <h2>同步状态</h2>
      <Descriptions bordered column={1}>
        <Descriptions.Item label="全局配置版本">{status?.version ?? '--'}</Descriptions.Item>
        <Descriptions.Item label="已接收上行条数">{status?.inbox_count ?? '--'}</Descriptions.Item>
      </Descriptions>
    </div>
  );
}
