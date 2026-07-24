import React, { useEffect, useState, useCallback } from 'react';
import {
  Card, Button, Form, Select, Input, Switch, Modal, message, Popconfirm,
  Tag, Empty, Spin, Typography, Row, Col, Space, Descriptions, Divider,
} from 'antd';
import {
  PlusOutlined, EditOutlined, DeleteOutlined, SendOutlined,
  BellOutlined, ClockCircleOutlined, RobotOutlined,
} from '@ant-design/icons';
import client from '../api/client';

const { Title, Text, Paragraph } = Typography;
const { Option } = Select;
const { TextArea } = Input;

// ── Types ──

interface TemplateType {
  value: string;
  label: string;
  desc: string;
}

interface FrequencyOption {
  value: string;
  label: string;
}

interface PushSubscription {
  id: number;
  user_id: number;
  template_type: string;
  frequency: string;
  cron_expression: string | null;
  custom_prompt: string | null;
  is_enabled: boolean;
  last_sent_at: string | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

// ── Labels ──

const TEMPLATE_LABELS: Record<string, string> = {
  daily_project: '每日项目摘要',
  todo_reminder: '待办提醒',
  token_usage: 'Token 用量',
  schedule_reminder: '日程提醒',
  daily_log_reminder: '日志填写提醒',
  knowledge_update: '知识库更新',
  custom: '自定义推送',
};

const FREQUENCY_LABELS: Record<string, string> = {
  hourly: '每小时',
  daily_9am: '每天 9:00',
  daily_6pm: '每天 18:00',
  workday_9am: '工作日 9:00',
  workday_4pm: '工作日 16:00',
  weekly_mon: '每周一 9:00',
  mon_wed_fri: '周一/三/五 9:00',
};

const ICONS: Record<string, string> = {
  daily_project: '📋',
  todo_reminder: '✅',
  token_usage: '🪙',
  schedule_reminder: '📅',
  daily_log_reminder: '📝',
  knowledge_update: '📚',
  custom: '🤖',
};

// ── Component ──

const FeishuPushSubscriptions: React.FC = () => {
  const [subscriptions, setSubscriptions] = useState<PushSubscription[]>([]);
  const [templates, setTemplates] = useState<TemplateType[]>([]);
  const [frequencies, setFrequencies] = useState<FrequencyOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [testingId, setTestingId] = useState<number | null>(null);
  const [form] = Form.useForm();
  const [submitting, setSubmitting] = useState(false);

  // ── Data fetching ──

  const fetchSubscriptions = useCallback(async () => {
    try {
      const res = await client.get('/feishu/push/subscriptions');
      setSubscriptions(res.data.data || []);
    } catch {
      // handled silently
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchMeta = useCallback(async () => {
    try {
      const [tRes, fRes] = await Promise.all([
        client.get('/feishu/push/templates'),
        client.get('/feishu/push/frequencies'),
      ]);
      setTemplates(tRes.data.data || []);
      setFrequencies(fRes.data.data || []);
    } catch {
      // handled silently
    }
  }, []);

  useEffect(() => {
    fetchSubscriptions();
    fetchMeta();
  }, [fetchSubscriptions, fetchMeta]);

  // ── Handlers ──

  const openCreate = () => {
    form.resetFields();
    form.setFieldsValue({ frequency: 'workday_9am' });
    setEditingId(null);
    setModalOpen(true);
  };

  const openEdit = (sub: PushSubscription) => {
    form.setFieldsValue({
      template_type: sub.template_type,
      frequency: sub.frequency,
      // Custom frequency is stored as a resolved cron expression.  Ask for a
      // fresh natural-language time when editing instead of treating that
      // internal value as new user input.
      cron_expression: sub.frequency === 'custom' ? '' : sub.cron_expression || '',
      custom_prompt: sub.custom_prompt || '',
    });
    setEditingId(sub.id);
    setModalOpen(true);
  };

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields();
      setSubmitting(true);

      const payload: Record<string, unknown> = {
        template_type: values.template_type,
        frequency: values.frequency,
      };
      if (values.cron_expression) payload.cron_expression = values.cron_expression;
      if (values.template_type === 'custom') payload.custom_prompt = values.custom_prompt || '';

      if (editingId) {
        await client.put(`/feishu/push/subscriptions/${editingId}`, payload);
        message.success('订阅已更新');
      } else {
        await client.post('/feishu/push/subscriptions', payload);
        message.success('订阅已创建');
      }

      setModalOpen(false);
      fetchSubscriptions();
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'errorFields' in err) return; // form validation
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || '操作失败';
      message.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await client.delete(`/feishu/push/subscriptions/${id}`);
      message.success('订阅已删除');
      fetchSubscriptions();
    } catch {
      message.error('删除失败');
    }
  };

  const handleTest = async (id: number) => {
    setTestingId(id);
    try {
      const res = await client.post(`/feishu/push/subscriptions/${id}/test`);
      message.success(res.data.message || '测试消息已由执行秘书发送，请查看飞书私聊');
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail || '发送失败';
      message.error(msg);
    } finally {
      setTestingId(null);
    }
  };

  const handleToggle = async (sub: PushSubscription) => {
    try {
      await client.put(`/feishu/push/subscriptions/${sub.id}`, { is_enabled: !sub.is_enabled });
      message.success(sub.is_enabled ? '已暂停' : '已启用');
      fetchSubscriptions();
    } catch {
      message.error('操作失败');
    }
  };

  // ── Derived state ──

  const selectedTemplate = Form.useWatch('template_type', form);
  const selectedFrequency = Form.useWatch('frequency', form);
  const isCustom = selectedTemplate === 'custom';
  const alreadyHasCustom = subscriptions.some(s => s.template_type === 'custom');
  const canCreateCustom = editingId !== null || !alreadyHasCustom;

  // ── Render ──

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 20, flexWrap: 'wrap', gap: 12 }}>
        <div>
          <Title level={4} style={{ margin: 0 }}>
            <BellOutlined style={{ marginRight: 8, color: '#3b82f6' }} />
            飞书推送订阅
          </Title>
          <Text type="secondary">配置定时推送，执行秘书 Bot 会按时向你的飞书私聊发送消息</Text>
        </div>
        <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
          新建订阅
        </Button>
      </div>

      <Spin spinning={loading}>
        {subscriptions.length === 0 && !loading ? (
          <Card>
            <Empty
              description={
                <div>
                  <Text type="secondary">暂无推送订阅</Text>
                  <br />
                  <Button type="link" onClick={openCreate}>创建第一个订阅</Button>
                </div>
              }
            />
          </Card>
        ) : (
          <Row gutter={[16, 16]}>
            {subscriptions.map(sub => (
              <Col xs={24} sm={24} md={12} lg={8} xl={8} key={sub.id}>
                <Card
                  hoverable
                  style={{
                    borderTop: `3px solid ${sub.is_enabled ? '#3b82f6' : '#d1d5db'}`,
                    opacity: sub.is_enabled ? 1 : 0.65,
                  }}
                  actions={[
                    <Button
                      type="text"
                      icon={<SendOutlined />}
                      loading={testingId === sub.id}
                      onClick={() => handleTest(sub.id)}
                      key="test"
                    >
                      测试
                    </Button>,
                    ...(sub.template_type === 'daily_log_reminder' ? [] : [
                      <Button type="text" icon={<EditOutlined />} onClick={() => openEdit(sub)} key="edit">编辑</Button>,
                      <Popconfirm title="确定删除此订阅？" onConfirm={() => handleDelete(sub.id)} okText="删除" cancelText="取消" key="delete">
                        <Button type="text" danger icon={<DeleteOutlined />}>删除</Button>
                      </Popconfirm>,
                    ]),
                  ]}
                >
                  <div style={{ marginBottom: 12 }}>
                    <Space>
                      <span style={{ fontSize: 24 }}>{ICONS[sub.template_type] || '📌'}</span>
                      <div>
                        <Text strong style={{ fontSize: 15 }}>
                          {TEMPLATE_LABELS[sub.template_type] || sub.template_type}
                        </Text>
                        <br />
                        <Tag color={sub.is_enabled ? 'blue' : 'default'} style={{ marginTop: 2 }}>
                          {sub.is_enabled ? '运行中' : '已暂停'}
                        </Tag>
                      </div>
                    </Space>
                  </div>

                  <Descriptions size="small" column={1} colon={false}>
                    <Descriptions.Item label={<><ClockCircleOutlined /> 频率</>}>
                      {FREQUENCY_LABELS[sub.frequency] || sub.frequency}
                      {sub.cron_expression && (
                        <Tag style={{ marginLeft: 6 }}>{sub.cron_expression}</Tag>
                      )}
                    </Descriptions.Item>
                    <Descriptions.Item label={<><RobotOutlined /> 发送 Bot</>}>
                      <Tag color="purple">执行秘书</Tag>
                    </Descriptions.Item>
                    {sub.last_sent_at && (
                      <Descriptions.Item label="上次发送">
                        {new Date(sub.last_sent_at).toLocaleString('zh-CN')}
                      </Descriptions.Item>
                    )}
                    {sub.last_error && (
                      <Descriptions.Item label="最近错误">
                        <Text type="danger" style={{ fontSize: 12 }}>{sub.last_error}</Text>
                      </Descriptions.Item>
                    )}
                    {sub.template_type === 'custom' && sub.custom_prompt && (
                      <Descriptions.Item label="推送描述">
                        <Paragraph ellipsis={{ rows: 2 }} style={{ fontSize: 12, margin: 0 }}>
                          {sub.custom_prompt}
                        </Paragraph>
                      </Descriptions.Item>
                    )}
                  </Descriptions>

                  <Divider style={{ margin: '10px 0' }} />
                  <Space style={{ width: '100%', justifyContent: 'space-between' }}>
                    <Text type="secondary" style={{ fontSize: 11 }}>
                      创建于 {new Date(sub.created_at).toLocaleDateString('zh-CN')}
                    </Text>
                    <Switch
                      size="small"
                      checked={sub.is_enabled}
                      onChange={() => handleToggle(sub)}
                    />
                  </Space>
                </Card>
              </Col>
            ))}
          </Row>
        )}
      </Spin>

      {/* ── Create/Edit Modal ── */}
      <Modal
        title={editingId ? '编辑推送订阅' : '新建推送订阅'}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={handleSubmit}
        confirmLoading={submitting}
        okText={editingId ? '保存' : '创建'}
        cancelText="取消"
        width={560}
        destroyOnClose
      >
        <Form form={form} layout="vertical" style={{ marginTop: 12 }}>
          {!editingId && (
            <Form.Item
              name="template_type"
              label="推送模板"
              rules={[{ required: true, message: '请选择推送模板' }]}
            >
              <Select placeholder="选择推送内容类型" onChange={() => form.setFieldValue('custom_prompt', '')}>
                {templates.map(t => {
                  const disabled = t.value === 'custom' && alreadyHasCustom;
                  return (
                    <Option key={t.value} value={t.value} disabled={disabled}>
                      <Space>
                        <span>{ICONS[t.value] || '📌'}</span>
                        <span>{t.label}</span>
                        {disabled && <Tag color="orange" style={{ fontSize: 10 }}>仅限 1 条</Tag>}
                      </Space>
                      <br />
                      <Text type="secondary" style={{ fontSize: 11, marginLeft: 24 }}>{t.desc}</Text>
                    </Option>
                  );
                })}
              </Select>
            </Form.Item>
          )}

          <Form.Item
            name="frequency"
            label="推送频率"
            rules={[{ required: true, message: '请选择推送频率' }]}
          >
            <Select placeholder="选择推送频率">
              {frequencies.map(f => (
                <Option key={f.value} value={f.value}>
                  <ClockCircleOutlined style={{ marginRight: 6 }} />
                  {f.label}
                </Option>
              ))}
            </Select>
          </Form.Item>

          {selectedFrequency !== 'custom' && (
            <Form.Item name="cron_expression" label="自定义 Cron（可选，高级）">
              <Input placeholder="留空使用上方预设频率，例如: 30 14 * * 1-5（工作日14:30）" />
            </Form.Item>
          )}

          {selectedFrequency === 'custom' && (
            <Form.Item name="cron_expression" label="自定义时间（一次提醒）" rules={[{ required: true, message: '请用自然语言输入未来时间' }]} extra="例如：今日中午12点38分提醒我；发送成功后该提醒自动停用">
              <Input placeholder="今日中午12点38分提醒我" />
            </Form.Item>
          )}

          {isCustom && (
            <Form.Item
              name="custom_prompt"
              label="推送内容描述"
              rules={[{ required: true, message: '请输入推送内容描述' }]}
              extra="用自然语言描述你想让 AI 生成什么内容"
            >
              <TextArea rows={3} placeholder="例如：每天早上总结我昨天的日报内容，并列出今天的所有待办" />
            </Form.Item>
          )}
        </Form>
      </Modal>
    </div>
  );
};

export default FeishuPushSubscriptions;
