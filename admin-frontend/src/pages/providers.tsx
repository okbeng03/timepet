import { Table } from 'antd';
import { useEffect, useState } from 'react';

import { adminGet } from '../services/http';

interface ProviderRow {
  id: string;
  kind: string;
  provider: string;
  base_url: string;
}

export default function ProvidersPage() {
  const [providers, setProviders] = useState<ProviderRow[]>([]);

  useEffect(() => {
    void adminGet<ProviderRow[]>('/providers').then(setProviders);
  }, []);

  return (
    <div>
      <h2>Provider 与场景路由</h2>
      <Table
        rowKey="id"
        dataSource={providers}
        pagination={false}
        columns={[
          { title: '类型', dataIndex: 'kind' },
          { title: '供应商', dataIndex: 'provider' },
          { title: '接口地址', dataIndex: 'base_url' },
        ]}
      />
    </div>
  );
}
