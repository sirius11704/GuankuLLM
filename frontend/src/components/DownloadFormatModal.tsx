import React, { useState, useEffect } from 'react';
import { Modal, Radio, Space, Button, message, Spin, Typography } from 'antd';
import { FileWordOutlined, FileExcelOutlined, FilePptOutlined } from '@ant-design/icons';
import client from '../api/client';

const { Text } = Typography;

interface FormatTemplate {
  id: number;
  name: string;
  file_type: string;
  description: string;
  usage_count: number;
}

interface DownloadFormatModalProps {
  visible: boolean;
  fileId: number;
  fileTitle: string;
  onCancel: () => void;
  onDownloaded: () => void;
}

const FILE_TYPES = [
  { key: 'docx', label: 'Word文档', icon: <FileWordOutlined />, ext: '.docx' },
  { key: 'xlsx', label: 'Excel表格', icon: <FileExcelOutlined />, ext: '.xlsx' },
  { key: 'ppt', label: 'PPT演示', icon: <FilePptOutlined />, ext: '.pptx' },
];

const DownloadFormatModal: React.FC<DownloadFormatModalProps> = ({
  visible,
  fileId,
  fileTitle,
  onCancel,
  onDownloaded,
}) => {
  const [fileType, setFileType] = useState<string>('docx');
  const [selectedTemplate, setSelectedTemplate] = useState<number | null>(null);
  const [templates, setTemplates] = useState<FormatTemplate[]>([]);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    if (visible && (fileType === 'docx' || fileType === 'ppt')) {
      loadTemplates(fileType);
    }
  }, [visible, fileType]);

  const loadTemplates = async (type: string) => {
    setLoading(true);
    try {
      const res = await client.get('/generated-files/formats', { params: { file_type: type } });
      if (res.data.success) setTemplates(res.data.data || []);
    } catch { message.error('加载格式模板失败'); }
    finally { setLoading(false); }
  };

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      const res = await client.post(`/generated-files/${fileId}/generate`, {
        file_type: fileType,
        format_template_id: (fileType === 'docx' || fileType === 'ppt') ? selectedTemplate : null,
      });
      if (res.data.success) {
        const link = document.createElement('a');
        link.href = res.data.data.download_url;
        link.download = '';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        message.success('文件生成成功，正在下载...');
        onDownloaded();
      }
    } catch (err: unknown) {
      message.error(err instanceof Error ? err.message : '文件生成失败');
    } finally { setGenerating(false); }
  };

  const showTemplateSelector = fileType === 'docx' || fileType === 'ppt';

  return (
    <Modal title={`下载: ${fileTitle}`} open={visible} onCancel={onCancel} footer={null} width={520} destroyOnClose>
      <div style={{ marginBottom: 20 }}>
        <Text strong style={{ display: 'block', marginBottom: 8 }}>选择文件类型</Text>
        <Radio.Group value={fileType} onChange={(e) => { setFileType(e.target.value); setSelectedTemplate(null); }}>
          <Space direction="vertical">
            {FILE_TYPES.map((ft) => (
              <Radio key={ft.key} value={ft.key}>
                <Space>{ft.icon}<span>{ft.label}</span><Text type="secondary">{ft.ext}</Text></Space>
              </Radio>
            ))}
          </Space>
        </Radio.Group>
      </div>
      {showTemplateSelector && (
        <div style={{ marginBottom: 20 }}>
          <Text strong style={{ display: 'block', marginBottom: 8 }}>
            {fileType === 'docx' ? '选择文档格式模板' : '选择PPT格式模板'}
          </Text>
          {loading ? <Spin size="small" /> : templates.length > 0 ? (
            <Radio.Group value={selectedTemplate} onChange={(e) => setSelectedTemplate(e.target.value)} style={{ width: '100%' }}>
              <Space direction="vertical" style={{ width: '100%' }}>
                {templates.map((t) => (
                  <Radio key={t.id} value={t.id} style={{ width: '100%' }}>
                    <div>
                      <Text strong>{t.name}</Text>
                      <Text type="secondary" style={{ marginLeft: 8 }}>(已用 {t.usage_count} 次)</Text>
                      {t.description && <div><Text type="secondary" style={{ fontSize: 12 }}>{t.description}</Text></div>}
                    </div>
                  </Radio>
                ))}
              </Space>
            </Radio.Group>
          ) : <Text type="secondary">暂无可用的格式模板，将使用默认格式</Text>}
        </div>
      )}
      <div style={{ textAlign: 'right' }}>
        <Button onClick={onCancel} style={{ marginRight: 8 }}>取消</Button>
        <Button type="primary" onClick={handleGenerate} loading={generating}
          disabled={showTemplateSelector && selectedTemplate === null && templates.length > 0}>
          确定生成
        </Button>
      </div>
    </Modal>
  );
};

export default DownloadFormatModal;
