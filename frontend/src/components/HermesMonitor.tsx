import React, { useEffect, useState, useCallback } from 'react';
import {
  Card, Row, Col, Button, Tag, Space, Typography, Statistic, Table,
  Modal, message, Badge, Empty, Tabs, Form, Input, Descriptions, Spin,
  Switch, Divider, Alert,
} from 'antd';
import {
  ApiOutlined, ReloadOutlined, ThunderboltOutlined, BugOutlined,
  CheckCircleOutlined, CloseCircleOutlined, ClockCircleOutlined,
  StopOutlined, EditOutlined, SaveOutlined, FileTextOutlined,
  ExperimentOutlined, BarChartOutlined, SyncOutlined,
} from '@ant-design/icons';
import ReactMarkdown from 'react-markdown';
import client from '../api/client';
import HermesOperationsDashboard from './HermesOperationsDashboard';

const { Title, Text } = Typography;
const { TextArea } = Input;

const cardStyle: React.CSSProperties = { borderRadius: 12, marginBottom: 16 };
const solidBg = 'linear-gradient(180deg, #ffffff 0%, #f7faff 100%)';
const FILE_NAMES = ['soul.md', 'agents.md', 'mcp.json'];

// ── Types ──

interface TasksData { active_count: number; tasks: { id: string; caller: string; elapsed_sec: number; prompt_preview: string }[] }

const LegacyHermesMonitor: React.FC = () => {

  const [snapshot, setSnapshot] = useState<any>(null);
  const [tasks, setTasks] = useState<TasksData | null>(null);
  const [loading, setLoading] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [fetchError, setFetchError] = useState('');

  const [fileContents, setFileContents] = useState<Record<string, string>>({});
  const [fileOriginals, setFileOriginals] = useState<Record<string, string>>({});
  const [fileMetas, setFileMetas] = useState<Record<string, { size: number; modified: string }>>({});
  const [activeFile, setActiveFile] = useState('soul.md');
  const [editMode, setEditMode] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loadingFile, setLoadingFile] = useState(false);

  const fetchMonitor = useCallback(async () => {
    try {
      const [monRes, taskRes] = await Promise.all([
        client.get('/system/hermes/monitor'),
        client.get('/hermes-control/tasks'),
      ]);
      setSnapshot(monRes.data);
      setTasks(taskRes.data);
      setFetchError('');
    } catch (e: any) {
      setFetchError(e.message || '获取监控数据失败');
    }
  }, []);

  const fetchAll = useCallback(async () => { setLoading(true); await fetchMonitor(); setLoading(false); }, [fetchMonitor]);

  useEffect(() => { fetchAll(); }, []);
  useEffect(() => {
    if (!autoRefresh) return;
    const iv = setInterval(fetchMonitor, 5000);
    return () => clearInterval(iv);
  }, [autoRefresh, fetchMonitor]);

  const fetchFile = async (filename: string) => {
    setLoadingFile(true);
    try {
      const r = await client.get('/hermes-control/project-files/' + filename);
      const d = r.data;
      setFileContents(prev => ({ ...prev, [filename]: d.content }));
      setFileOriginals(prev => ({ ...prev, [filename]: d.content }));
      setFileMetas(prev => ({ ...prev, [filename]: { size: d.size_bytes, modified: d.last_modified } }));
    } catch { /* ignore */ }
    finally { setLoadingFile(false); }
  };

  useEffect(() => { FILE_NAMES.forEach(f => fetchFile(f)); }, []);

  const isDirty = (fileContents[activeFile] || '') !== (fileOriginals[activeFile] || '');

  const handleSave = async () => {
    const content = fileContents[activeFile];
    if (!content?.trim()) { message.error('文件内容不能为空'); return; }
    setSaving(true);
    try {
      await client.put('/hermes-control/project-files/' + activeFile, { content });
      message.success(activeFile + ' 已保存，Hermes 下次调用时自动生效');
      setFileOriginals(prev => ({ ...prev, [activeFile]: content }));
      setEditMode(false);
      fetchFile(activeFile);
    } catch (e: any) { message.error('保存失败: ' + (e.response?.data?.detail || e.message)); }
    finally { setSaving(false); }
  };

  const handleKill = (taskId: string) => {
    Modal.confirm({
      title: '确认终止', content: '终止任务 ' + taskId + '？',
      okText: '终止', okType: 'danger' as const,
      onOk: async () => {
        await client.post('/hermes-control/tasks/kill', { task_id: taskId });
        message.success('已终止'); fetchAll();
      },
    });
  };

  const hermesOnline = snapshot?.is_healthy;
  const successRate = snapshot?.stats?.total_calls
    ? Math.round((snapshot.stats.total_ok / snapshot.stats.total_calls) * 100) : 0;

  return (
    <div style={{ paddingBottom: 32 }}>
      <Card style={{ ...cardStyle, overflow: 'hidden' }} bodyStyle={{ padding: 0 }}>
        <div style={{ padding: '20px 28px', background: 'linear-gradient(135deg, #10b981 0%, #059669 55%, #047857 100%)', color: '#fff' }}>
          <Row gutter={[24, 16]} align="middle">
            <Col xs={24} xl={16}>
              <Space size={12}>
                <div style={{ width: 48, height: 48, borderRadius: 14, background: 'rgba(255,255,255,0.18)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  <ExperimentOutlined style={{ fontSize: 24, color: '#fff' }} />
                </div>
                <div>
                  <Title level={3} style={{ color: '#fff', margin: 0 }}>Hermes 监控中心</Title>
                  <Text style={{ color: 'rgba(255,255,255,0.88)' }}>实时运行状态 · 项目文件编辑</Text>
                </div>
              </Space>
            </Col>
            <Col xs={24} xl={8} style={{ textAlign: 'right' }}>
              <Space wrap>
                <Button ghost icon={<ReloadOutlined />} onClick={fetchAll} loading={loading}>刷新</Button>
                <Button ghost icon={<SyncOutlined />} onClick={() => setAutoRefresh(!autoRefresh)}
                  type={autoRefresh ? 'primary' : 'default'}>
                  {autoRefresh ? '自动 (5s)' : '手动'}
                </Button>
              </Space>
            </Col>
          </Row>
        </div>
      </Card>

      {/* Status cards */}
      <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
        {[
          { t: 'Hermes', v: hermesOnline ? '在线' : '离线', c: hermesOnline ? '#52c41a' : '#ff4d4f',
            icon: <ApiOutlined />, s: snapshot ? 'v' + snapshot.hermes_version : '' },
          { t: '活跃任务', v: (tasks?.active_count || 0) + ' 个', c: tasks?.active_count ? '#fa8c16' : '#8c8c8c',
            icon: <BugOutlined />, s: snapshot?.is_busy ? '处理中' : '空闲' },
          { t: '成功率', v: successRate + '%', c: successRate >= 90 ? '#52c41a' : successRate >= 50 ? '#fa8c16' : '#ff4d4f',
            icon: <CheckCircleOutlined />, s: snapshot ? snapshot.stats.total_ok + '/' + snapshot.stats.total_calls : '' },
          { t: '场均耗时', v: snapshot?.stats?.avg_elapsed_ms ? (snapshot.stats.avg_elapsed_ms / 1000).toFixed(1) + 's' : '—',
            c: '#3b82f6', icon: <ClockCircleOutlined />, s: '' },
        ].map(card => (
          <Col xs={12} sm={12} xl={6} key={card.t}>
            <Card style={{ ...cardStyle, background: solidBg }} bodyStyle={{ padding: 18 }}>
              <Space direction="vertical" size={4} style={{ width: '100%' }}>
                <Space><span style={{ fontSize: 18 }}>{card.icon}</span><Text type="secondary">{card.t}</Text></Space>
                <Text style={{ color: card.c, fontWeight: 700, fontSize: 22 }}>{card.v}</Text>
                {card.s ? <Text type="secondary" style={{ fontSize: 11 }}>{card.s}</Text> : null}
              </Space>
            </Card>
          </Col>
        ))}
      </Row>

      {fetchError && <Alert message={'获取监控数据失败: ' + fetchError} type="warning" showIcon style={{ marginBottom: 16 }} closable onClose={() => setFetchError('')} />}

      <Row gutter={[16, 16]}>
        <Col xs={24} xl={14}>
          <Card title={<Space><BugOutlined /> 活跃任务 {tasks && tasks.active_count > 0 && <Badge count={tasks.active_count} />}</Space>}
            extra={<Button size="small" onClick={fetchAll} icon={<ReloadOutlined />}>刷新</Button>}
            style={{ ...cardStyle, background: solidBg }}>
            {!tasks || tasks.tasks.length === 0 ? <Empty description="当前无活跃任务" image={Empty.PRESENTED_IMAGE_SIMPLE} /> : (
              <Table dataSource={tasks.tasks} rowKey="id" size="small" pagination={false}
                columns={[
                  { title: 'ID', dataIndex: 'id', width: 120, render: (v: string) => <Text code style={{ fontSize: 11 }}>{v}</Text> },
                  { title: '来源', dataIndex: 'caller', width: 100 },
                  { title: '耗时', dataIndex: 'elapsed_sec', width: 60, render: (v: number) => v.toFixed(0) + 's' },
                  { title: '预览', dataIndex: 'prompt_preview', ellipsis: true },
                  { title: '', width: 60, render: (_: any, r: any) =>
                    <Button type="link" danger size="small" icon={<StopOutlined />} onClick={() => handleKill(r.id)}>终止</Button> },
                ]} />
            )}
          </Card>

          <Card title={<Space><BarChartOutlined /> 任务历史 ({snapshot?.history?.length || 0})</Space>} style={{ ...cardStyle, background: solidBg, marginTop: 16 }}>
            {snapshot?.history && snapshot.history.length > 0 ? (
              <Table dataSource={snapshot.history} rowKey="task_id" size="small"
                pagination={{ pageSize: 10, showSizeChanger: true, pageSizeOptions: ['5', '10', '20'], showTotal: (t: number) => '共 ' + t + ' 条' }}
                columns={[
                  { title: '时间', dataIndex: 'started_at', width: 80, render: (v: string) => v ? v.slice(11, 19) : '-' },
                  { title: '来源', dataIndex: 'caller', width: 120 },
                  { title: '状态', dataIndex: 'status', width: 80,
                    render: (v: string) => <Tag color={v === 'done' ? 'green' : v === 'timeout' ? 'orange' : 'red'}>{v === 'done' ? '完成' : v === 'timeout' ? '超时' : '失败'}</Tag> },
                  { title: '耗时', dataIndex: 'elapsed_ms', width: 80, render: (v: number) => v > 1000 ? (v / 1000).toFixed(1) + 's' : v + 'ms' },
                ]} />
            ) : <Empty description="暂无历史" image={Empty.PRESENTED_IMAGE_SIMPLE} />}
          </Card>
        </Col>

        <Col xs={24} xl={10}>
          <Card title={<Space><ThunderboltOutlined /> 运行统计</Space>} style={{ ...cardStyle, background: solidBg }}>
            {snapshot ? (
              <Descriptions column={1} size="small">
                <Descriptions.Item label="Hermes 版本">{snapshot.hermes_version || '—'}</Descriptions.Item>
                <Descriptions.Item label="健康状态">{snapshot.is_healthy ? <Tag color="green">正常</Tag> : <Tag color="red">异常</Tag>}</Descriptions.Item>
                <Descriptions.Item label="总调用">{snapshot.stats.total_calls}</Descriptions.Item>
                <Descriptions.Item label="成功/超时/失败">{snapshot.stats.total_ok}/{snapshot.stats.total_timeouts}/{snapshot.stats.total_failures}</Descriptions.Item>
                <Descriptions.Item label="场均耗时">{(snapshot.stats.avg_elapsed_ms / 1000).toFixed(2)}s</Descriptions.Item>
              </Descriptions>
            ) : <Spin />}
          </Card>
          <Card title="快捷操作" size="small" style={{ ...cardStyle, background: solidBg, marginTop: 16 }}>
            <Space direction="vertical" style={{ width: '100%' }}>
              <Button block onClick={async () => {
                try { const r = await client.post('/hermes-control/diagnose');
                  Modal.info({ title: '诊断结果', content: r.data.recommendation || '检查完成', width: 500 }); }
                catch (e: any) { message.error(e.response?.data?.detail || '失败'); }
              }} icon={<ExperimentOutlined />}>运行诊断</Button>
              <Button block onClick={() => {
                Modal.confirm({ title: '确认自修复', content: '检查 Hermes 进程和数据库，不修改配置。',
                  onOk: async () => {
                    try { const r = await client.post('/hermes-control/repair'); message.success(r.data.message || '完成'); }
                    catch (e: any) { message.error(e.response?.data?.detail || '失败'); }
                  }});
              }} icon={<CheckCircleOutlined />}>自修复</Button>
            </Space>
          </Card>
        </Col>
      </Row>

      {/* File Editor */}
      <Card
        title={<Space><FileTextOutlined /> 项目文件编辑器 <Tag color="blue">Hermes 配置</Tag></Space>}
        extra={<Space>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {fileMetas[activeFile] ? fileMetas[activeFile].modified?.slice(0, 16) + ' · ' + (fileMetas[activeFile].size / 1024).toFixed(1) + 'KB' : ''}
          </Text>
          {editMode ? (
            <>
              <Button size="small" onClick={() => { setFileContents(prev => ({ ...prev, [activeFile]: fileOriginals[activeFile] || '' })); setEditMode(false); }} disabled={saving}>放弃</Button>
              <Button size="small" type="primary" icon={<SaveOutlined />} onClick={handleSave} loading={saving} disabled={!isDirty}>保存</Button>
            </>
          ) : (
            <Button size="small" icon={<EditOutlined />} onClick={() => setEditMode(true)}>编辑</Button>
          )}
        </Space>}
        style={{ ...cardStyle, background: solidBg, marginTop: 16 }}
      >
        <Tabs activeKey={activeFile} onChange={(k) => { setActiveFile(k); setEditMode(false); }}
          items={FILE_NAMES.map(fn => ({
            key: fn,
            label: <span>{fn} {fileContents[fn] !== fileOriginals[fn] && <Tag color="orange" style={{ marginLeft: 4 }}>已修改</Tag>}</span>,
            children: loadingFile ? <Spin /> : (
              <Row gutter={16}>
                <Col xs={24} lg={editMode ? 24 : 12}>
                  {editMode ? (
                    <TextArea value={fileContents[fn] || ''}
                      onChange={e => setFileContents(prev => ({ ...prev, [fn]: e.target.value }))}
                      rows={24}
                      style={{ fontFamily: fn.endsWith('.json') ? 'monospace' : 'inherit', fontSize: 14 }}
                    />
                  ) : (
                    <div style={{ background: '#fafafa', borderRadius: 8, padding: 16, maxHeight: 600, overflow: 'auto', fontFamily: fn.endsWith('.json') ? 'monospace' : 'inherit', whiteSpace: 'pre-wrap', fontSize: 14 }}>
                      {fileContents[fn] || '(空)'}
                    </div>
                  )}
                </Col>
                {!editMode && !fn.endsWith('.json') && (
                  <Col xs={24} lg={12}>
                    <div style={{ background: '#fff', borderRadius: 8, padding: 16, border: '1px solid #f0f0f0', maxHeight: 600, overflow: 'auto' }}>
                      <Text type="secondary" style={{ marginBottom: 8, display: 'block' }}>Markdown 预览</Text>
                      <ReactMarkdown>{fileContents[fn] || ''}</ReactMarkdown>
                    </div>
                  </Col>
                )}
                {!editMode && fn.endsWith('.json') && (
                  <Col xs={24} lg={12}>
                    <div style={{ background: '#1e1e1e', borderRadius: 8, padding: 16, maxHeight: 600, overflow: 'auto', color: '#d4d4d4', fontFamily: 'monospace', fontSize: 13, whiteSpace: 'pre-wrap' }}>
                      {(() => { try { return JSON.stringify(JSON.parse(fileContents[fn] || '{}'), null, 2); } catch { return fileContents[fn] || ''; } })()}
                    </div>
                  </Col>
                )}
              </Row>
            ),
          }))}
        />
        <Divider style={{ margin: '8px 0' }} />
        <Text type="secondary" style={{ fontSize: 11 }}>
          编辑保存后，Hermes 下次调用自动加载。修改 soul.md 可调整行为规则和工具调用策略。
        </Text>
      </Card>
    </div>
  );
};

const HermesMonitor: React.FC = () => <HermesOperationsDashboard />;

export default HermesMonitor;
