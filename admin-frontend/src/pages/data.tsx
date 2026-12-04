import { Card, Col, List, Row, Statistic } from 'antd';
import { useEffect, useState } from 'react';

import { adminGet } from '../services/http';

interface TaskRow {
  id: string;
  name: string;
  status: string;
}

interface PointsSummary {
  points_total: number;
  records: { id: string; delta: number; reason: string }[];
}

export default function DataPage() {
  const [tasks, setTasks] = useState<TaskRow[]>([]);
  const [points, setPoints] = useState<PointsSummary | null>(null);

  useEffect(() => {
    void adminGet<TaskRow[]>('/data/tasks?user_id=u1').then(setTasks);
    void adminGet<PointsSummary>('/data/points?user_id=u1').then(setPoints);
  }, []);

  return (
    <div>
      <h2>任务与闹钟</h2>
      <Row gutter={16}>
        <Col span={12}>
          <Card title="任务">
            <List
              dataSource={tasks}
              renderItem={(item) => <List.Item>{`${item.name}（${item.status}）`}</List.Item>}
            />
          </Card>
        </Col>
        <Col span={12}>
          <Card title="积分">
            <Statistic title="当前积分" value={points?.points_total ?? 0} />
            <List
              dataSource={points?.records ?? []}
              renderItem={(item) => (
                <List.Item>{`${item.reason}：${item.delta > 0 ? '+' : ''}${item.delta}`}</List.Item>
              )}
            />
          </Card>
        </Col>
      </Row>
    </div>
  );
}
