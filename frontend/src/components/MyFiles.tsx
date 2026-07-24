import React, { useState, useEffect, useCallback } from 'react';
import { Table, Button, Modal, Typography, Space, Tag, message, Empty, Tooltip } from 'antd';
import { DownloadOutlined, DeleteOutlined, EyeOutlined, FileTextOutlined } from '@ant-design/icons';
import client from '../api/client';

const { Text } = Typography;

interface GeneratedFile {
  id: number; title: string; source_module: string; created_at: string;
  generated_format: string | null; generated_path: string | null;
}

const MOD_LABELS: Record<string, string> = {
  agent: '智能体', project: '项目管理', editor: '文档编辑',
  evaluation: '后评价', knowledge: '知识库', risk: '风险分析',
  chat: '智能对话', contract: '合同管理', training: '培训学习',
  wecom: '企业微信', executive_secretary: '执行秘书',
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

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await client.get('/generated-files/', { params: { offset: (page - 1) * ps, limit: ps } });
      if (res.data.success) { setFiles(res.data.data || []); setTotal(res.data.meta?.total || 0); }
    } catch { message.error('加载失败'); }
    finally { setLoading(false); }
  }, [page]);

  useEffect(() => { load(); }, [load]);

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
          <Tooltip title={r.generated_format ? '下载' : '该文件暂不可下载'}>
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
        <Text type="secondary">共 {total} 条</Text>
      </div>

      <Table columns={cols} dataSource={files} rowKey="id" loading={loading} scroll={{ x: 800 }}
        pagination={{ current: page, pageSize: ps, total, onChange: (p) => setPage(p), showTotal: (t) => `共 ${t} 条` }}
        locale={{ emptyText: <Empty description="暂无生成文件" /> }} />

      <Modal title={`预览: ${previewTitle}`} open={previewOpen} onCancel={() => setPreviewOpen(false)} footer={null} width={720}>
        <div style={{ maxHeight: '60vh', overflow: 'auto', whiteSpace: 'pre-wrap', padding: 16, background: '#fafafa', borderRadius: 8, fontSize: 14, lineHeight: 1.8 }}>
          {previewBody || <Text type="secondary">（无内容）</Text>}
        </div>
      </Modal>
    </div>
  );
};

export default MyFiles;
