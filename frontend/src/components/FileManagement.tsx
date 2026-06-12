import React, { useState, useEffect, useCallback } from 'react';
import { Tabs, Table, Button, Modal, Typography, Space, Tag, message, Select, Empty } from 'antd';
import { DownloadOutlined, DeleteOutlined, EyeOutlined, FileTextOutlined } from '@ant-design/icons';
import client from '../api/client';
import FormatManager from './FormatManager';
import DownloadFormatModal from './DownloadFormatModal';

const { Text } = Typography;

interface GeneratedFile {
  id: number;
  user_id: number;
  title: string;
  source_module: string;
  created_at: string;
  generated_format: string | null;
}

interface UserOption {
  id: number;
  full_name: string;
}

const SOURCE_MODULE_LABELS: Record<string, string> = {
  agent: '智能体', project: '项目管理', editor: '文档编辑',
  evaluation: '后评价', knowledge: '知识库', risk: '风险分析',
  chat: '智能对话', contract: '合同管理', training: '培训学习',
};

const FileManagement: React.FC = () => {
  const [files, setFiles] = useState<GeneratedFile[]>([]);
  const [loading, setLoading] = useState(false);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const [filterUserId, setFilterUserId] = useState<number | undefined>();
  const [users, setUsers] = useState<UserOption[]>([]);
  const [previewVisible, setPreviewVisible] = useState(false);
  const [previewContent, setPreviewContent] = useState('');
  const [previewTitle, setPreviewTitle] = useState('');
  const [downloadModalVisible, setDownloadModalVisible] = useState(false);
  const [selectedFile, setSelectedFile] = useState<GeneratedFile | null>(null);
  const [activeTab, setActiveTab] = useState('files');

  useEffect(() => {
    client.get('/users/').then((res) => setUsers(Array.isArray(res.data) ? res.data : [])).catch(() => {});
  }, []);

  const loadFiles = useCallback(async () => {
    setLoading(true);
    try {
      const res = await client.get('/generated-files/admin/all', {
        params: { user_id: filterUserId, offset: (page - 1) * pageSize, limit: pageSize },
      });
      if (res.data.success) { setFiles(res.data.data || []); setTotal(res.data.meta?.total || 0); }
    } catch { message.error('加载文件列表失败'); }
    finally { setLoading(false); }
  }, [page, filterUserId]);

  useEffect(() => { if (activeTab === 'files') loadFiles(); }, [loadFiles, activeTab]);

  const handlePreview = async (file: GeneratedFile) => {
    try {
      const res = await client.get(`/generated-files/${file.id}`);
      if (res.data.success) { setPreviewTitle(file.title); setPreviewContent(res.data.data.content_text || ''); setPreviewVisible(true); }
    } catch { message.error('加载文件内容失败'); }
  };

  const handleDelete = async (file: GeneratedFile) => {
    Modal.confirm({
      title: '确认删除',
      content: `确定要删除"${file.title}"吗？`,
      onOk: async () => {
        try { await client.delete(`/generated-files/admin/files/${file.id}`); message.success('删除成功'); loadFiles(); }
        catch { message.error('删除失败'); }
      },
    });
  };

  const columns = [
    { title: '用户ID', dataIndex: 'user_id', key: 'user_id', width: 80 },
    { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true,
      render: (text: string) => <Space><FileTextOutlined style={{ color: '#3b82f6' }} /><Text strong>{text}</Text></Space> },
    { title: '来源', dataIndex: 'source_module', key: 'source_module', width: 100,
      render: (mod: string) => <Tag>{SOURCE_MODULE_LABELS[mod] || mod || '未知'}</Tag> },
    { title: '生成时间', dataIndex: 'created_at', key: 'created_at', width: 180,
      render: (ts: string) => ts ? new Date(ts).toLocaleString('zh-CN') : '-' },
    { title: '已生成格式', dataIndex: 'generated_format', key: 'generated_format', width: 100,
      render: (fmt: string | null) => fmt ? <Tag color="green">{fmt.toUpperCase()}</Tag> : '-' },
    { title: '操作', key: 'actions', width: 200,
      render: (_: unknown, record: GeneratedFile) => (
        <Space>
          <Button type="link" size="small" icon={<EyeOutlined />} onClick={() => handlePreview(record)}>预览</Button>
          <Button type="link" size="small" icon={<DownloadOutlined />}
            onClick={() => { setSelectedFile(record); setDownloadModalVisible(true); }}>下载</Button>
          <Button type="link" size="small" danger icon={<DeleteOutlined />} onClick={() => handleDelete(record)}>删除</Button>
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Tabs activeKey={activeTab} onChange={setActiveTab}>
        <Tabs.TabPane tab="文件浏览" key="files">
          <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Space>
              <Text>用户筛选:</Text>
              <Select allowClear placeholder="全部用户" style={{ width: 200 }}
                value={filterUserId} onChange={(v) => { setFilterUserId(v); setPage(1); }}
                options={users.map((u: UserOption) => ({ label: u.full_name, value: u.id }))}
                showSearch optionFilterProp="label" />
            </Space>
            <Text type="secondary">共 {total} 条记录</Text>
          </div>
          <Table columns={columns} dataSource={files} rowKey="id" loading={loading}
            pagination={{ current: page, pageSize, total, onChange: (p) => setPage(p), showTotal: (t) => `共 ${t} 条` }}
            locale={{ emptyText: <Empty description="暂无生成文件" /> }} />
        </Tabs.TabPane>
        <Tabs.TabPane tab="格式管理" key="formats">
          <FormatManager />
        </Tabs.TabPane>
      </Tabs>
      <Modal title={`预览: ${previewTitle}`} open={previewVisible} onCancel={() => setPreviewVisible(false)} footer={null} width={720}>
        <div style={{ maxHeight: '60vh', overflow: 'auto', whiteSpace: 'pre-wrap', padding: 16, background: '#fafafa', borderRadius: 8, fontSize: 14, lineHeight: 1.8 }}>
          {previewContent || <Text type="secondary">（无内容）</Text>}
        </div>
      </Modal>
      {selectedFile && (
        <DownloadFormatModal visible={downloadModalVisible} fileId={selectedFile.id} fileTitle={selectedFile.title}
          onCancel={() => setDownloadModalVisible(false)} onDownloaded={() => { setDownloadModalVisible(false); loadFiles(); }} />
      )}
    </div>
  );
};

export default FileManagement;
