import React, { useEffect, useState } from 'react';
import { Button, Form, Input, Modal, Popconfirm, Space, Table, Tag, Typography, message } from 'antd';
import { DeleteOutlined, EditOutlined } from '@ant-design/icons';
import dayjs from 'dayjs';
import client from '../api/client';

const { Text } = Typography;
const { TextArea } = Input;

export interface DailyLogItem {
  id: number;
  log_type: 'department' | 'project';
  department?: string;
  project_id?: number;
  project_name?: string;
  user_id: number;
  user_name: string;
  log_date: string;
  content: string;
  source: string;
  updated_at: string;
  can_edit: boolean;
  can_delete: boolean;
}

interface DailyLogLibraryModalProps {
  open: boolean;
  onClose: () => void;
  onChanged?: () => void;
}

const DailyLogLibraryModal: React.FC<DailyLogLibraryModalProps> = ({ open, onClose, onChanged }) => {
  const [logs, setLogs] = useState<DailyLogItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [editing, setEditing] = useState<DailyLogItem | null>(null);
  const [saving, setSaving] = useState(false);
  const [form] = Form.useForm();

  const loadLogs = async () => {
    setLoading(true);
    try {
      const response = await client.get<DailyLogItem[]>('/daily-logs/', { params: { limit: 200 } });
      setLogs(response.data || []);
    } catch {
      message.error('无法加载日志库');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { if (open) loadLogs(); }, [open]);

  const startEdit = (log: DailyLogItem) => {
    form.setFieldsValue({ content: log.content });
    setEditing(log);
  };

  const saveEdit = async () => {
    if (!editing) return;
    try {
      const values = await form.validateFields();
      setSaving(true);
      await client.put(`/daily-logs/${editing.id}`, { content: values.content });
      message.success('日志已更新');
      setEditing(null);
      loadLogs();
      onChanged?.();
    } catch (error: unknown) {
      if (error && typeof error === 'object' && 'errorFields' in error) return;
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(detail || '更新失败');
    } finally {
      setSaving(false);
    }
  };

  const deleteLog = async (logId: number) => {
    try {
      await client.delete(`/daily-logs/${logId}`);
      message.success('日志已删除');
      loadLogs();
      onChanged?.();
    } catch (error: unknown) {
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(detail || '删除失败');
    }
  };

  return (
    <>
      <Modal title="日志库" open={open} onCancel={onClose} footer={null} width={1120} destroyOnClose>
        <Table<DailyLogItem> rowKey="id" loading={loading} dataSource={logs}
          pagination={{ pageSize: 8, showSizeChanger: false }} scroll={{ x: 980 }}
          columns={[
            { title: '日期', dataIndex: 'log_date', width: 105, render: value => dayjs(value).format('M月D日') },
            { title: '类型', dataIndex: 'log_type', width: 105, render: value => <Tag color={value === 'project' ? 'purple' : 'blue'}>{value === 'project' ? '项目日志' : '部门日志'}</Tag> },
            { title: '填写人', dataIndex: 'user_name', width: 110 },
            { title: '部门 / 项目', width: 190, render: (_, log) => log.log_type === 'project' ? log.project_name || '-' : log.department || '-' },
            { title: '工作内容', dataIndex: 'content', render: value => <Text style={{ whiteSpace: 'pre-wrap' }} ellipsis={{ tooltip: value }}>{value}</Text> },
            {
              title: '操作', width: 155, fixed: 'right', render: (_, log) => (
                <Space size="small">
                  <Button type="link" size="small" icon={<EditOutlined />} disabled={!log.can_edit} onClick={() => startEdit(log)}>编辑</Button>
                  {log.can_delete && <Popconfirm title="确定删除这条日志？" onConfirm={() => deleteLog(log.id)} okText="删除" cancelText="取消"><Button type="link" danger size="small" icon={<DeleteOutlined />}>删除</Button></Popconfirm>}
                </Space>
              ),
            },
          ]} />
        <Text type="secondary">编辑仅在日志填写当天和次日开放；查看与删除权限由系统按账号、项目和部门岗位实时判断。</Text>
      </Modal>
      <Modal title="编辑日志" open={Boolean(editing)} onCancel={() => setEditing(null)} onOk={saveEdit} confirmLoading={saving} okText="保存" cancelText="取消">
        <Form form={form} layout="vertical"><Form.Item name="content" label="工作内容" rules={[{ required: true, message: '请填写工作内容' }]}><TextArea rows={8} maxLength={3000} showCount /></Form.Item></Form>
      </Modal>
    </>
  );
};

export default DailyLogLibraryModal;
