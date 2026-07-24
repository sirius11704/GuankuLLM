import React, { useEffect, useState } from 'react';
import { Alert, Form, Input, List, Modal, Select, Spin, message } from 'antd';
import dayjs from 'dayjs';
import client from '../api/client';

const { TextArea } = Input;

export type DailyLogMode = 'department' | 'project';

interface SchedulePrompt {
  id: number;
  name: string;
  scheduled_at?: string;
  project_name?: string;
  source?: 'schedule' | 'wbs';
}

interface DailyLogContext {
  department: string;
  available_projects: { id: number; name: string }[];
  today_schedules: SchedulePrompt[];
  today: string;
}

interface UnifiedDailyLogModalProps {
  open: boolean;
  mode: DailyLogMode;
  onClose: () => void;
  onSubmitted?: () => void;
}

const UnifiedDailyLogModal: React.FC<UnifiedDailyLogModalProps> = ({ open, mode, onClose, onSubmitted }) => {
  const [form] = Form.useForm();
  const [loading, setLoading] = useState(false);
  const [contextLoading, setContextLoading] = useState(false);
  const [context, setContext] = useState<DailyLogContext | null>(null);

  useEffect(() => {
    if (!open) return;
    form.resetFields();
    setContextLoading(true);
    client.get<DailyLogContext>('/daily-logs/context')
      .then(response => {
        setContext(response.data);
        if (mode === 'project' && response.data.available_projects.length === 1) {
          form.setFieldValue('project_id', response.data.available_projects[0].id);
        }
      })
      .catch(() => message.error('无法加载日志填写信息'))
      .finally(() => setContextLoading(false));
  }, [open, mode, form]);

  const handleSubmit = async (values: Record<string, unknown>) => {
    setLoading(true);
    try {
      await client.post('/daily-logs/', {
        log_type: mode,
        project_id: mode === 'project' ? values.project_id : undefined,
        content: values.content,
      });
      message.success(`${mode === 'department' ? '部门' : '项目'}日志提交成功`);
      onSubmitted?.();
      onClose();
    } catch (error: unknown) {
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(detail || '日志提交失败');
    } finally {
      setLoading(false);
    }
  };

  const title = `${mode === 'department' ? '填写部门日志' : '填写项目日志'} — ${dayjs().format('YYYY年M月D日')}`;
  const hasProjects = (context?.available_projects.length || 0) > 0;

  return (
    <Modal title={title} open={open} onCancel={onClose} onOk={() => form.submit()}
      confirmLoading={loading} okText="提交日志" cancelText="取消" width={620} destroyOnClose>
      <Spin spinning={contextLoading}>
        <Form form={form} layout="vertical" onFinish={handleSubmit}>
          {mode === 'department' ? (
            <Form.Item label="所属部门（系统自动带入）">
              <Input value={context?.department || '未设置部门'} disabled />
            </Form.Item>
          ) : (
            <Form.Item name="project_id" label="当前任职项目"
              rules={[{ required: true, message: '请选择当前任职的项目' }]}
              extra={hasProjects ? '仅显示已在项目人员分工中绑定的项目。' : '当前未绑定任何项目，无法填写项目日志。'}>
              <Select placeholder="选择项目" disabled={!hasProjects} showSearch optionFilterProp="label">
                {(context?.available_projects || []).map(project => (
                  <Select.Option key={project.id} value={project.id} label={project.name}>{project.name}</Select.Option>
                ))}
              </Select>
            </Form.Item>
          )}
          <Alert type="info" showIcon message="今日日程提醒"
            description={context?.today_schedules?.length ? (
              <List size="small" dataSource={context.today_schedules} renderItem={schedule => (
                <List.Item>
                  {(schedule.scheduled_at ? dayjs(schedule.scheduled_at).format('HH:mm ') : '')}
                  {schedule.source === 'wbs' ? '[WBS] ' : ''}
                  {schedule.name}{schedule.project_name ? `（${schedule.project_name}）` : ''}
                </List.Item>
              )} />
            ) : '今日暂无已登记日程，可直接描述实际完成的工作。'}
            style={{ marginBottom: 16 }} />
          <Form.Item name="content" label="工作内容" rules={[{ required: true, message: '请描述今天完成的工作内容' }]}>
            <TextArea rows={7} placeholder="描述完成事项、工作进展、沟通协调、问题与下一步计划……" maxLength={3000} showCount />
          </Form.Item>
        </Form>
      </Spin>
    </Modal>
  );
};

export default UnifiedDailyLogModal;
