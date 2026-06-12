import React, { useState, useEffect, useCallback } from 'react';
import {
  Table, Button, Modal, Form, Input, Select, Switch, Space, Tag, message,
  Typography, Popconfirm, Empty,
} from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, ThunderboltOutlined } from '@ant-design/icons';
import client from '../api/client';

const { Text } = Typography;
const { TextArea } = Input;

interface FormatTemplate {
  id: number;
  name: string;
  file_type: string;
  config_json: string;
  description: string;
  is_active: boolean;
  is_system: boolean;
  usage_count: number;
}

const FormatManager: React.FC = () => {
  const [templates, setTemplates] = useState<FormatTemplate[]>([]);
  const [loading, setLoading] = useState(false);
  const [modalVisible, setModalVisible] = useState(false);
  const [editingTemplate, setEditingTemplate] = useState<FormatTemplate | null>(null);
  const [suggesting, setSuggesting] = useState(false);
  const [form] = Form.useForm();
  const [configPreview, setConfigPreview] = useState('');

  const loadTemplates = useCallback(async () => {
    setLoading(true);
    try {
      const res = await client.get('/generated-files/admin/formats');
      if (res.data.success) setTemplates(res.data.data || []);
    } catch { message.error('加载格式模板失败'); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { loadTemplates(); }, [loadTemplates]);

  const handleSave = async () => {
    try {
      const values = await form.validateFields();
      const payload = { ...values, config_json: configPreview || values.config_json || '{}' };
      if (editingTemplate) {
        await client.put(`/generated-files/admin/formats/${editingTemplate.id}`, payload);
        message.success('格式模板已更新');
      } else {
        await client.post('/generated-files/admin/formats', payload);
        message.success('格式模板已创建');
      }
      setModalVisible(false); form.resetFields(); setConfigPreview(''); setEditingTemplate(null);
      loadTemplates();
    } catch (err: unknown) {
      if (err instanceof Error) message.error('保存失败: ' + err.message);
    }
  };

  const handleSuggest = async () => {
    const name = form.getFieldValue('name');
    const fileType = form.getFieldValue('file_type');
    const scenario = form.getFieldValue('description') || '';
    if (!name || !fileType) { message.warning('请先填写格式名称和文件类型'); return; }
    setSuggesting(true);
    try {
      const res = await client.post('/generated-files/admin/formats/suggest', {
        name, file_type: fileType, scenario_description: scenario,
      });
      if (res.data.success) {
        const config = JSON.stringify(res.data.data.format_config || res.data.data, null, 2);
        setConfigPreview(config);
        form.setFieldsValue({ config_json: config });
        message.success('Hermes 格式建议已返回');
      }
    } catch (err: unknown) {
      message.error(err instanceof Error ? err.message : '获取格式建议失败');
    } finally { setSuggesting(false); }
  };

  const handleToggle = async (template: FormatTemplate) => {
    try {
      await client.patch(`/generated-files/admin/formats/${template.id}/toggle`);
      message.success(template.is_active ? '已停用' : '已启用');
      loadTemplates();
    } catch { message.error('操作失败'); }
  };

  const handleDelete = async (template: FormatTemplate) => {
    try {
      await client.delete(`/generated-files/admin/formats/${template.id}`);
      message.success('格式模板已删除');
      loadTemplates();
    } catch (err: unknown) {
      message.error(err instanceof Error ? err.message : '删除失败');
    }
  };

  const openCreateModal = () => {
    setEditingTemplate(null); form.resetFields(); setConfigPreview(''); setModalVisible(true);
  };

  const openEditModal = (template: FormatTemplate) => {
    setEditingTemplate(template);
    form.setFieldsValue({ name: template.name, file_type: template.file_type, description: template.description, config_json: template.config_json });
    setConfigPreview(template.config_json);
    setModalVisible(true);
  };

  const columns = [
    { title: '名称', dataIndex: 'name', key: 'name', ellipsis: true },
    { title: '类型', dataIndex: 'file_type', key: 'file_type', width: 80,
      render: (t: string) => <Tag>{t.toUpperCase()}</Tag> },
    { title: '描述', dataIndex: 'description', key: 'description', ellipsis: true, width: 200 },
    { title: '使用次数', dataIndex: 'usage_count', key: 'usage_count', width: 80 },
    { title: '状态', dataIndex: 'is_active', key: 'is_active', width: 80,
      render: (active: boolean, record: FormatTemplate) => (
        <Switch checked={active} size="small" onChange={() => handleToggle(record)} />
      ),
    },
    { title: '操作', key: 'actions', width: 160,
      render: (_: unknown, record: FormatTemplate) => (
        <Space>
          <Button type="link" size="small" icon={<EditOutlined />} onClick={() => openEditModal(record)}>编辑</Button>
          {!record.is_system && (
            <Popconfirm title="确定删除此格式？" onConfirm={() => handleDelete(record)}>
              <Button type="link" size="small" danger icon={<DeleteOutlined />}>删除</Button>
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between' }}>
        <Text strong style={{ fontSize: 16 }}>格式模板管理</Text>
        <Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>新增格式</Button>
      </div>
      <Table columns={columns} dataSource={templates} rowKey="id" loading={loading}
        pagination={false} locale={{ emptyText: <Empty description="暂无格式模板" /> }} />
      <Modal title={editingTemplate ? '编辑格式模板' : '新增格式模板'} open={modalVisible}
        onCancel={() => { setModalVisible(false); form.resetFields(); setConfigPreview(''); }}
        onOk={handleSave} width={720} destroyOnClose>
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="格式名称" rules={[{ required: true, message: '请输入格式名称' }]}>
            <Input placeholder="如: 工程建设可行性研究报告格式" />
          </Form.Item>
          <Form.Item name="file_type" label="文件类型" rules={[{ required: true, message: '请选择文件类型' }]}>
            <Select>
              <Select.Option value="docx">Word文档 (docx)</Select.Option>
              <Select.Option value="ppt">PPT演示 (ppt)</Select.Option>
            </Select>
          </Form.Item>
          <Form.Item name="description" label="场景描述">
            <Input placeholder="描述此格式适合什么类型的文档/场景" />
          </Form.Item>
          <Form.Item>
            <Button icon={<ThunderboltOutlined />} onClick={handleSuggest} loading={suggesting} type="dashed" block>
              调用 Hermes 获取格式建议
            </Button>
          </Form.Item>
          <Form.Item name="config_json" label="格式配置 JSON">
            <TextArea rows={8} placeholder="格式规范 JSON（可手动编辑或通过 Hermes 自动填充）" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
};

export default FormatManager;
