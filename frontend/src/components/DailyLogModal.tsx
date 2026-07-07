import React, { useState, useEffect } from 'react';
import { Modal, Form, Input, Select, message } from 'antd';
import dayjs from 'dayjs';
import client from '../api/client';
import type { Project } from '../types';

const { TextArea } = Input;

interface DailyLogModalProps {
  open: boolean;
  onClose: () => void;
  onSubmitted?: () => void;
}

const DailyLogModal: React.FC<DailyLogModalProps> = ({ open, onClose, onSubmitted }) => {
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);

  useEffect(() => {
    if (open) {
      form.resetFields();
      client.get<Project[]>('/projects')
        .then(r => setProjects(r.data || []))
        .catch(() => {});
    }
  }, [open, form]);

  const handleSubmit = async (values: Record<string, unknown>) => {
    setLoading(true);
    try {
      await client.post(`/projects/${values.project_id}/work-logs`, {
        project_id: values.project_id,
        log_date: dayjs().format('YYYY-MM-DD'),
        content: values.content,
        hours: 8,
      });
      message.success('日报提交成功');
      onSubmitted?.();
      onClose();
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } } };
      message.error(err?.response?.data?.detail || '提交失败');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Modal title={`写日报 — ${dayjs().format('YYYY年M月D日')}`} open={open}
      onCancel={onClose} onOk={() => form.submit()}
      confirmLoading={loading} okText="提交日报" cancelText="取消" width={560}>
      <Form form={form} layout="vertical" onFinish={handleSubmit}>
        <Form.Item name="project_id" label="关联项目" rules={[{ required: true, message: '请选择项目' }]}>
          <Select placeholder="选择要提交日报的项目" showSearch optionFilterProp="label" allowClear>
            {projects.map(p => (
              <Select.Option key={p.id} value={p.id} label={p.name}>{p.name}</Select.Option>
            ))}
          </Select>
        </Form.Item>
        <Form.Item name="content" label="工作内容" rules={[{ required: true, message: '请填写今日工作内容' }]}>
          <TextArea rows={6} placeholder="描述今日完成的工作内容、进展、遇到的问题等..." maxLength={2000} showCount />
        </Form.Item>
      </Form>
    </Modal>
  );
};

export default DailyLogModal;
