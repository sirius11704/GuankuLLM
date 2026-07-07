import React, { useState, useEffect, useCallback } from 'react';
import { Table, Button, Modal, Typography, Space, Tag, message, Empty, Tooltip, Upload, Alert, Card, Progress } from 'antd';
import { DownloadOutlined, DeleteOutlined, EyeOutlined, FileTextOutlined, SwapOutlined, UploadOutlined, InboxOutlined } from '@ant-design/icons';
import client from '../api/client';
import DownloadFormatModal from './DownloadFormatModal';

const { Text } = Typography;

interface GeneratedFile {
  id: number; title: string; source_module: string; created_at: string;
  generated_format: string | null; generated_path: string | null;
}

interface FileTask {
  id: number; user_id: number; user_name: string; original_message: string;
  status: string; result_text?: string; created_at: string; expires_at: string;
}

const MOD_LABELS: Record<string, string> = {
  agent: '智能体', project: '项目管理', editor: '文档编辑',
  evaluation: '后评价', knowledge: '知识库', risk: '风险分析',
  chat: '智能对话', contract: '合同管理', training: '培训学习',
  wecom: '企业微信',
};

const MyFiles: React.FC = () => {
  const [files, setFiles] = useState<GeneratedFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const ps = 20;
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewBody, setPreviewBody] = useState('');
  const [previewTitle, setPreviewTitle] = useState('');
  const [fmtOpen, setFmtOpen] = useState(false);
  const [sel, setSel] = useState<GeneratedFile | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [pendingTasks, setPendingTasks] = useState<FileTask[]>([]);
  const [taskResults, setTaskResults] = useState<Record<number, string>>({});

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await client.get('/generated-files/', { params: { offset: (page - 1) * ps, limit: ps } });
      if (res.data.success) { setFiles(res.data.data || []); setTotal(res.data.meta?.total || 0); }
    } catch { message.error('加载失败'); }
    finally { setLoading(false); }
  }, [page]);

  const loadTasks = async () => {
    try { const r = await client.get('/file-tasks/pending'); setPendingTasks(r.data || []); } catch {}
  };

  useEffect(() => { load(); loadTasks(); }, [load]);

  const preview = async (f: GeneratedFile) => {
    try {
      const res = await client.get(`/generated-files/${f.id}`);
      if (res.data.success) { setPreviewTitle(f.title); setPreviewBody(res.data.data.content_text || ''); setPreviewOpen(true); }
    } catch { message.error('加载失败'); }
  };

  const download = async (f: GeneratedFile) => {
    if (!f.generated_format) return;
    try {
      const res = await client.get(`/generated-files/download/${f.id}`, { responseType: 'blob' });
      const blob = new Blob([res.data]);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = `${f.title}.${f.generated_format}`;
      document.body.appendChild(a); a.click();
      document.body.removeChild(a); window.URL.revokeObjectURL(url);
      message.success('下载成功');
    } catch { message.error('下载失败'); }
  };

  const del = (f: GeneratedFile) => {
    Modal.confirm({
      title: '确认删除', content: `确定删除"${f.title}"？`,
      onOk: async () => { try { await client.delete(`/generated-files/${f.id}`); message.success('已删除'); load(); } catch { message.error('删除失败'); } },
    });
  };

  const handleUpload = async () => {
    if (!uploadFile) return;
    setUploadLoading(true);
    try {
      const fd = new FormData(); fd.append('file', uploadFile);
      await client.post('/knowledge/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      message.success('已上传到知识库，Hermes 已分析完毕');
      setUploadFile(null); setUploadOpen(false); load();
    } catch { message.error('上传失败'); }
    setUploadLoading(false);
  };

  const handleUploadForTask = async (taskId: number) => {
    if (!uploadFile) return;
    setUploadLoading(true);
    try {
      const fd = new FormData(); fd.append('file', uploadFile);
      await client.post(`/file-tasks/${taskId}/upload`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      message.success('文件已上传，Hermes 正在分析...');
      setUploadFile(null); setUploadOpen(false); loadTasks();
      for (let i = 0; i < 15; i++) {
        await new Promise(r => setTimeout(r, 3000));
        try {
          const r = await client.get(`/file-tasks/${taskId}`);
          if (r.data?.status === 'done') { setTaskResults(p => ({ ...p, [taskId]: r.data.result_text || '完成' })); load(); loadTasks(); break; }
        } catch { break; }
      }
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } } };
      message.error(err?.response?.data?.detail || '上传失败');
    }
    setUploadLoading(false);
  };

  const cols = [
    { title: '标题', dataIndex: 'title', key: 'title',
      render: (t: string, r: GeneratedFile) => <a onClick={() => preview(r)} style={{ wordBreak: 'break-word' }}><Space><FileTextOutlined style={{ color: '#3b82f6', flexShrink: 0 }} /><Text strong>{t}</Text></Space></a> },
    { title: '来源', dataIndex: 'source_module', key: 'src', width: 90,
      render: (m: string) => <Tag color={m === 'wecom' ? 'purple' : 'default'}>{MOD_LABELS[m] || m || '未知'}</Tag> },
    { title: '时间', dataIndex: 'created_at', key: 'ts', width: 130,
      render: (ts: string) => ts ? new Date(ts).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }) : '-' },
    { title: '格式', dataIndex: 'generated_format', key: 'fmt', width: 72,
      render: (f: string | null) => f ? <Tag color="green">{f.toUpperCase()}</Tag> : <Tag color="default">-</Tag> },
    { title: '操作', key: 'act', width: 250, fixed: 'right' as const,
      render: (_: unknown, r: GeneratedFile) => (
        <Space size={0} wrap>
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => preview(r)}>预览</Button>
          <Button type="link" size="small" icon={<SwapOutlined />} onClick={() => { setSel(r); setFmtOpen(true); }}>生成格式</Button>
          <Tooltip title={r.generated_format ? '下载' : '请先生成格式'}>
            <Button type="link" size="small" icon={<DownloadOutlined />} disabled={!r.generated_format} onClick={() => download(r)}>下载</Button>
          </Tooltip>
          <Button type="link" size="small" danger icon={<DeleteOutlined />} onClick={() => del(r)}>删除</Button>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Text strong style={{ fontSize: 16 }}>我的文件</Text>
        <Space>
          <Text type="secondary">共 {total} 条</Text>
          <Button type="primary" icon={<UploadOutlined />} onClick={() => setUploadOpen(true)}>上传文件</Button>
        </Space>
      </div>

      {pendingTasks.length > 0 && (
        <Card size="small" title="等待上传的企微文件任务" style={{ marginBottom: 16, borderColor: '#f59e0b' }}>
          {pendingTasks.map((t: FileTask) => {
            const expired = new Date(t.expires_at) < new Date();
            return (
              <Alert key={t.id} type={expired ? 'error' : 'warning'}
                message={<Space>{t.original_message}{expired && <Tag color="red">已超时</Tag>}</Space>}
                description={taskResults[t.id]
                  ? <div style={{ whiteSpace: 'pre-wrap', maxHeight: 200, overflow: 'auto', fontSize: 12, background: '#f0fdf4', padding: 8, borderRadius: 4 }}>
                      <Text strong>分析结果：</Text>{taskResults[t.id]}</div>
                  : <Text type="secondary">上传文件后 Hermes 会自动分析</Text>}
                action={!expired && !taskResults[t.id]
                  ? <Button size="small" type="primary" onClick={() => { setUploadFile(null); setUploadOpen(true); }}>上传 (任务 #{t.id})</Button>
                  : undefined}
                style={{ marginBottom: 8 }}
              />
            );
          })}
        </Card>
      )}

      <Table columns={cols} dataSource={files} rowKey="id" loading={loading} scroll={{ x: 800 }}
        pagination={{ current: page, pageSize: ps, total, onChange: (p) => setPage(p), showTotal: (t) => `共 ${t} 条` }}
        locale={{ emptyText: <Empty description="暂无生成文件" /> }} />

      <Modal title={`预览: ${previewTitle}`} open={previewOpen} onCancel={() => setPreviewOpen(false)} footer={null} width={720}>
        <div style={{ maxHeight: '60vh', overflow: 'auto', whiteSpace: 'pre-wrap', padding: 16, background: '#fafafa', borderRadius: 8, fontSize: 14, lineHeight: 1.8 }}>
          {previewBody || <Text type="secondary">（无内容）</Text>}
        </div>
      </Modal>

      <Modal title="上传文件" open={uploadOpen} onCancel={() => { setUploadOpen(false); setUploadFile(null); }}
        onOk={handleUpload} confirmLoading={uploadLoading} okText="上传" cancelText="取消" width={520}>
        <Space direction="vertical" style={{ width: '100%' }}>
          <Text type="secondary">支持 PDF、Word、Excel、TXT 格式。上传后 Hermes 会自动分析和分类。</Text>
          <Upload.Dragger multiple={false} maxCount={1}
            beforeUpload={(file: File) => { setUploadFile(file); return false; }}
            onRemove={() => setUploadFile(null)}>
            <p className="ant-upload-drag-icon"><InboxOutlined /></p>
            <p className="ant-upload-text">点击或拖拽文件到此区域</p>
          </Upload.Dragger>
        </Space>
      </Modal>

      {sel && (
        <DownloadFormatModal visible={fmtOpen} fileId={sel.id} fileTitle={sel.title}
          onCancel={() => setFmtOpen(false)}
          onGenerated={() => { setFmtOpen(false); load(); }} />
      )}
    </div>
  );
};

export default MyFiles;
