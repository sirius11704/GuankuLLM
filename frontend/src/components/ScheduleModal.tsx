import React, { useState, useEffect } from 'react';
import { Modal, Form, Input, Select, DatePicker, Radio, message } from 'antd';
import type { Dayjs } from 'dayjs';
import dayjs from 'dayjs';
import client from '../api/client';
import type { Project, ScheduleItem } from '../types';

const { TextArea } = Input;

interface ScheduleModalProps {
  open: boolean;
  onClose: () => void;
  onCreated?: (schedule: ScheduleItem) => void;
}

const ScheduleModal: React.FC<ScheduleModalProps> = ({ open, onClose, onCreated }) => {
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [scheduleType, setScheduleType] = useState<'normal' | 'project'>('normal');

  useEffect(() => {
    if (open) {
      form.resetFields();
      form.setFieldsValue({ scheduled_at: dayjs().second(0).millisecond(0), type: 'normal' });
      setScheduleType('normal');
      client.get<Project[]>('/projects')
        .then(r => setProjects(r.data || []))
        .catch(() => {});
    }
  }, [open, form]);

  const handleSubmit = async (values: Record<string, unknown>) => {
    setLoading(true);
    try {
      const payload = {
        name: values.name as string,
        description: (values.description as string) || '',
        project_id: scheduleType === 'project' ? (values.project_id as number) : undefined,
        scheduled_at: (values.scheduled_at as Dayjs).second(0).millisecond(0).format('YYYY-MM-DDTHH:mm:ss'),
        type: scheduleType,
        source: 'web',
      };
      const res = await client.post<ScheduleItem>('/schedules/', payload);
      message.success('日程创建成功');
      onCreated?.(res.data);
      onClose();
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } } };
      message.error(err?.response?.data?.detail || '创建失败');
    } finally {
      setLoading(false);
    }
  };

  return (
    <Modal title="新建日程" open={open} onCancel={onClose} onOk={() => form.submit()}
      confirmLoading={loading} okText="创建" cancelText="取消" width={520}>
      <Form form={form} layout="vertical" onFinish={handleSubmit}>
        <Form.Item name="name" label="日程名称" rules={[{ required: true, message: '请输入日程名称' }]}>
          <Input placeholder="例如：项目周例会、方案评审会..." maxLength={100} />
        </Form.Item>
        <Form.Item name="type" label="日程类型">
          <Radio.Group value={scheduleType}
            onChange={e => { setScheduleType(e.target.value); form.setFieldsValue({ project_id: undefined }); }}>
            <Radio.Button value="normal">普通日程</Radio.Button>
            <Radio.Button value="project">项目日程</Radio.Button>
          </Radio.Group>
        </Form.Item>
        {scheduleType === 'project' && (
          <Form.Item name="project_id" label="关联项目" rules={[{ required: true, message: '请选择关联项目' }]}>
            <Select placeholder="选择项目" showSearch optionFilterProp="label" allowClear>
              {projects.map(p => (
                <Select.Option key={p.id} value={p.id} label={p.name}>{p.name}</Select.Option>
              ))}
            </Select>
          </Form.Item>
        )}
        <Form.Item name="scheduled_at" label="日程时间" rules={[{ required: true }]}>
          <DatePicker
            showTime={{ format: 'HH:mm' }}
            format="YYYY-MM-DD HH:mm"
            style={{ width: '100%' }}
          />
        </Form.Item>
        <Form.Item name="description" label="描述（可选）">
          <TextArea rows={3} placeholder="补充日程的详细信息..." maxLength={500} showCount />
        </Form.Item>
      </Form>
    </Modal>
  );
};

export default ScheduleModal;
