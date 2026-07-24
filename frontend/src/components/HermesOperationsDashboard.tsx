import React, { useCallback, useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Col, Empty, Progress, Row, Space, Statistic, Table, Tabs, Tag, Typography } from 'antd';
import { ClockCircleOutlined, DatabaseOutlined, ExclamationCircleOutlined, ReloadOutlined, RobotOutlined, ThunderboltOutlined } from '@ant-design/icons';
import client from '../api/client';

const { Title, Text } = Typography;

const statusColor: Record<string, string> = { done: 'green', succeeded: 'green', running: 'blue', timeout: 'orange', timed_out: 'orange', failed: 'red' };
const statusText: Record<string, string> = { done: '完成', succeeded: '完成', running: '运行中', timeout: '超时', timed_out: '超时', failed: '失败' };

const HermesOperationsDashboard: React.FC = () => {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const refresh = useCallback(async () => {
    setLoading(true);
    try { setData((await client.get('/hermes-control/operations-dashboard')).data); } finally { setLoading(false); }
  }, []);
  useEffect(() => { refresh(); const id = window.setInterval(refresh, 5000); return () => window.clearInterval(id); }, [refresh]);

  const summary = data?.summary || {};
  const activeTasks = data?.active_tasks || [];
  const alerts = data?.alerts || [];
  const history = data?.history || [];
  const successRate = summary.total_calls ? Math.round(summary.success_count / summary.total_calls * 100) : 0;
  const taskColumns = [
    { title: '调用人', dataIndex: 'caller', render: (value: string) => <Text strong>{value || '系统调用'}</Text> },
    { title: '渠道', dataIndex: 'channel', width: 90, render: (value: string) => <Tag>{value || 'web'}</Tag> },
    { title: 'Agent', dataIndex: 'agent_key', width: 130, render: (value: string) => value || '默认' },
    { title: '任务摘要', dataIndex: 'prompt_summary', ellipsis: true },
    { title: '状态', dataIndex: 'status', width: 90, render: (value: string) => <Tag color={statusColor[value] || 'default'}>{statusText[value] || value}</Tag> },
    { title: '耗时', key: 'elapsed', width: 90, render: (_: unknown, row: any) => `${Math.round(row.elapsed_sec ?? (row.elapsed_ms || 0) / 1000)} 秒` },
  ];
  return <div style={{ padding: '0 0 32px' }}>
    <Card bordered={false} style={{ marginBottom: 16, background: 'linear-gradient(120deg,#0f766e,#2563eb)', color: '#fff' }}>
      <Row align="middle" justify="space-between"><Col><Space><RobotOutlined style={{ fontSize: 28 }} /><div><Title level={3} style={{ color: '#fff', margin: 0 }}>Hermes 运行驾驶舱</Title><Text style={{ color: 'rgba(255,255,255,.82)' }}>真实调用、卡顿告警、飞书 Token 与历史任务，每 5 秒刷新</Text></div></Space></Col><Col><Button ghost icon={<ReloadOutlined />} loading={loading} onClick={refresh}>立即刷新</Button></Col></Row>
    </Card>
    <Row gutter={[16,16]}>
      <Col xs={12} xl={6}><Card><Statistic title="运行中任务" value={summary.active_tasks || 0} prefix={<ThunderboltOutlined />} valueStyle={{ color: summary.active_tasks ? '#d97706' : '#16a34a' }} /></Card></Col>
      <Col xs={12} xl={6}><Card><Statistic title="成功率" value={successRate} suffix="%" valueStyle={{ color: successRate >= 90 ? '#16a34a' : '#d97706' }} /></Card></Col>
      <Col xs={12} xl={6}><Card><Statistic title="今日飞书 Token" value={summary.today_tokens || 0} prefix={<DatabaseOutlined />} /></Card></Col>
      <Col xs={12} xl={6}><Card><Statistic title="飞书已绑定用户" value={data?.feishu?.bound_users || 0} suffix={`/ ${data?.feishu?.connected_bots || 0} Bot 在线`} /></Card></Col>
    </Row>
    <Tabs style={{ marginTop: 16 }} items={[
      { key: 'live', label: <span>实时运行 {activeTasks.length > 0 && <Badge count={activeTasks.length} />}</span>, children: <Card title="正在执行的任务" extra={<Tag color={data?.health?.hermes ? 'green' : 'red'}>{data?.health?.hermes ? 'Hermes 正常' : 'Hermes 异常'}</Tag>}>{activeTasks.length ? <Table rowKey="task_id" size="small" pagination={false} columns={taskColumns} dataSource={activeTasks} /> : <Empty description="当前没有运行中的任务" />}</Card> },
      { key: 'alerts', label: <span><ExclamationCircleOutlined /> 异常与卡顿 {alerts.length > 0 && <Badge count={alerts.length} />}</span>, children: <Card title="需要关注的运行事件">{alerts.length ? <Table rowKey={(row: any) => `${row.type}-${row.task.task_id}`} size="small" pagination={{ pageSize: 10 }} columns={[{ title: '级别', dataIndex: 'level', width: 90, render: (v: string) => <Tag color={v === 'critical' ? 'red' : 'orange'}>{v === 'critical' ? '严重' : '关注'}</Tag> }, { title: '事件', dataIndex: 'type', width: 150 }, ...taskColumns]} dataSource={alerts.map((a: any) => ({ ...a.task, type: a.type, level: a.level }))} /> : <Alert type="success" showIcon message="当前没有卡顿、超时或失败任务" />}</Card> },
      { key: 'history', label: '任务历史', children: <Card title={`近期任务历史（${history.length}）`}><Table rowKey="task_id" size="small" pagination={{ pageSize: 10 }} columns={[...taskColumns, { title: '开始时间', dataIndex: 'started_at', width: 165, render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '-' }]} dataSource={history} /></Card> },
      { key: 'tokens', label: '飞书 Token', children: <Card title="今日按真实姓名统计"><Table rowKey="name" size="small" pagination={false} columns={[{ title: '系统真实姓名', dataIndex: 'name' }, { title: '调用次数', dataIndex: 'calls', width: 120 }, { title: 'Token 消耗', dataIndex: 'tokens', width: 160, render: (v: number) => v.toLocaleString() }]} dataSource={data?.token_users || []} locale={{ emptyText: '今日暂无已记录的 Token 调用' }} /></Card> },
    ]} />
  </div>;
};

export default HermesOperationsDashboard;
