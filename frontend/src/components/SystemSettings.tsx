import React, { useEffect, useState } from 'react';
import { Tabs, Form, Input, Button, Select, message, Card, Table, Tag, Typography, Space, Alert, Pagination, Empty, Switch, Divider } from 'antd';
import { SettingOutlined, TeamOutlined, MonitorOutlined, SaveOutlined, FileTextOutlined, KeyOutlined } from '@ant-design/icons';
import client from '../api/client';
import dayjs from 'dayjs';
import ReactMarkdown from 'react-markdown';
import OnboardingManagement from './OnboardingManagement';

const { Title, Text } = Typography;
const { Option } = Select;

interface SystemConfig {
    active_model: string;
    deepseek_api_key: string;
    deepseek_base_url: string;
    deepseek_model: string;
    deepseek_thinking_enabled: string;
    deepseek_reasoning_effort: string;
    qwen_api_key: string;
    qwen_base_url: string;
    gpt_api_key?: string;
    gpt_base_url?: string;
    gemini_api_key?: string;
    gemini_base_url?: string;
}

interface AccessLog {
    id: number;
    timestamp: string;
    ip_address: string;
    method: string;
    path: string;
    status_code: number;
    process_time: number;
    username: string;
    is_registered: boolean;
}

interface UpdateLogItem {
    version: string;
    date: string;
    title: string;
    content: string;
}

const SystemSettings: React.FC = () => {
    const [config, setConfig] = useState<SystemConfig | null>(null);
    const [loading, setLoading] = useState(false);
    const [logs, setLogs] = useState<AccessLog[]>([]);
    const [logLoading, setLogLoading] = useState(false);
    const [updateLogs, setUpdateLogs] = useState<UpdateLogItem[]>([]);
    const [currentLogPage, setCurrentLogPage] = useState(1);
    const [apiKeySaving, setApiKeySaving] = useState<Record<string, boolean>>({});
    const [apiKeyValues, setApiKeyValues] = useState<Record<string, string>>({});
    const [form] = Form.useForm();
    const activeModel = Form.useWatch('active_model', form);

    const fetchConfig = async () => {
        try {
            const res = await client.get('/system/config');
            const data = res.data;
            setConfig(data);
            form.setFieldsValue({
                ...data,
                deepseek_thinking_enabled: data.deepseek_thinking_enabled === 'true' || data.deepseek_thinking_enabled === true,
            });
        } catch (err) {
            message.error("Failed to load configuration");
        }
    };

    const fetchLogs = async () => {
        setLogLoading(true);
        try {
            const res = await client.get('/system/logs?limit=100');
            setLogs(res.data);
        } catch (err) {
            message.error("Failed to load logs");
        } finally {
            setLogLoading(false);
        }
    };

    const fetchUpdateLog = async () => {
        try {
            const res = await client.get('/system/update-log');
            if (res.data.logs) {
                setUpdateLogs(res.data.logs);
            }
        } catch (err) {
            console.error(err);
        }
    };

    useEffect(() => {
        fetchConfig();
        fetchUpdateLog();
    }, []);

    const handleSaveConfig = async (values?: SystemConfig) => {
        const formValues = values || form.getFieldsValue();
        setLoading(true);
        try {
            const payload = {
                ...formValues,
                deepseek_thinking_enabled: formValues.deepseek_thinking_enabled ? 'true' : 'false',
            };
            await client.post('/system/config', payload);
            message.success("系统配置已更新");
        } catch (err) {
            message.error("保存失败");
        } finally {
            setLoading(false);
        }
    };

    const handleSaveApiKey = async (provider: string) => {
        const key = apiKeyValues[provider];
        if (!key || key.trim().length < 10) {
            message.warning("请输入有效的 API Key（至少10个字符）");
            return;
        }
        setApiKeySaving(prev => ({ ...prev, [provider]: true }));
        try {
            await client.put(`/system/api-keys/${provider}`, { api_key: key.trim() });
            message.success(`${provider} API Key 已更新`);
            setApiKeyValues(prev => ({ ...prev, [provider]: '' }));
            fetchConfig(); // Refresh masked keys
        } catch (err) {
            message.error(`${provider} API Key 保存失败`);
        } finally {
            setApiKeySaving(prev => ({ ...prev, [provider]: false }));
        }
    };

    const logColumns = [
        { title: '时间', dataIndex: 'timestamp', key: 'timestamp', render: (t: string) => dayjs(t).format('YYYY-MM-DD HH:mm:ss') },
        { title: '用户', dataIndex: 'username', key: 'username', render: (text: string, r: AccessLog) => (
            <Space>
                {text}
                {r.is_registered ? <Tag color="blue">注册用户</Tag> : <Tag color="default">访客</Tag>}
            </Space>
        )},
        { title: 'IP地址', dataIndex: 'ip_address', key: 'ip_address' },
        { title: '请求路径', dataIndex: 'path', key: 'path', render: (text: string, r: AccessLog) => (
            <Space>
                <Tag>{r.method}</Tag>
                {text}
            </Space>
        )},
        { title: '状态', dataIndex: 'status_code', key: 'status_code', render: (code: number) => (
            <Tag color={code === 200 ? 'green' : code >= 400 ? 'red' : 'orange'}>{code}</Tag>
        )},
        { title: '耗时 (s)', dataIndex: 'process_time', key: 'process_time', render: (t: number) => t.toFixed(3) }
    ];

    const items = [
        {
            key: '1',
            label: <span><SettingOutlined />模型设置</span>,
            children: (
                <Card title="大模型配置" variant="borderless">
                    <Alert title="注意：切换模型将影响全系统的AI功能，包括WBS生成、合同分析等。" type="warning" showIcon style={{ marginBottom: 24 }} />
                        <Form.Item name="active_model" label="当前生效模型" rules={[{ required: true }]}>
                            <Select>
                                <Option value="deepseek">DeepSeek</Option>
                                <Option value="qwen">通义千问 (Qwen)</Option>
                            </Select>
                        </Form.Item>

                        {activeModel === 'deepseek' && (
                            <>
                                <Form.Item name="deepseek_model" label="DeepSeek 模型名称">
                                    <Input placeholder="deepseek-v4-pro" />
                                </Form.Item>
                                <Form.Item name="deepseek_thinking_enabled" label="思考模式" valuePropName="checked">
                                    <Switch checkedChildren="开启" unCheckedChildren="关闭" />
                                </Form.Item>
                                <Form.Item name="deepseek_reasoning_effort" label="推理强度">
                                    <Select>
                                        <Option value="high">High</Option>
                                        <Option value="max">Max</Option>
                                    </Select>
                                </Form.Item>
                            </>
                        )}

                        <Form.Item>
                            <Button type="primary" htmlType="submit" icon={<SaveOutlined />} loading={loading}>
                                保存配置
                            </Button>
                        </Form.Item>

                    <Divider />
                    <Title level={5}><KeyOutlined /> API Key 管理</Title>
                    <Text type="secondary" style={{ display: 'block', marginBottom: 16 }}>
                        修改后立即生效，新 Key 将覆盖环境变量中的配置。
                    </Text>

                    {[
                        { provider: 'deepseek', label: 'DeepSeek', currentKey: config?.deepseek_api_key },
                        { provider: 'qwen', label: '通义千问', currentKey: config?.qwen_api_key },
                        { provider: 'gpt', label: 'OpenAI (GPT)', currentKey: config?.gpt_api_key },
                        { provider: 'gemini', label: 'Google Gemini', currentKey: config?.gemini_api_key },
                    ].map(({ provider, label, currentKey }) => (
                        <div key={provider} style={{ display: 'flex', alignItems: 'flex-start', gap: 8, marginBottom: 12 }}>
                            <div style={{ flex: 1 }}>
                                <Text strong>{label}</Text>
                                <div style={{ fontSize: 12, color: '#999', marginBottom: 4 }}>
                                    当前：{currentKey || '未配置'}
                                </div>
                                <Input.Password
                                    placeholder={`输入新的 ${label} API Key`}
                                    value={apiKeyValues[provider] || ''}
                                    onChange={e => setApiKeyValues(prev => ({ ...prev, [provider]: e.target.value }))}
                                    onPressEnter={() => handleSaveApiKey(provider)}
                                />
                            </div>
                            <Button
                                type="primary"
                                size="small"
                                loading={apiKeySaving[provider]}
                                onClick={() => handleSaveApiKey(provider)}
                                style={{ marginTop: 22 }}
                            >
                                保存
                            </Button>
                        </div>
                    ))}
                </Card>
            )
        },
        {
            key: '2',
            label: <span><TeamOutlined />用户管理</span>,
            children: <Alert type="info" showIcon message="用户管理已统一到人员管理" description="账号、真实姓名、飞书绑定与项目职责现在由“人员管理”统一维护，避免出现多套用户信息。" />
        },
        {
            key: 'onboarding',
            label: <span><TeamOutlined />飞书入职开户</span>,
            children: <OnboardingManagement />,
        },
        {
            key: '3',
            label: <span><MonitorOutlined />访问日志</span>,
            children: (
                <Card title="系统访问日志" extra={<Button onClick={fetchLogs} loading={logLoading}>刷新</Button>}>
                    <Table 
                        dataSource={logs} 
                        columns={logColumns} 
                        rowKey="id" 
                        size="small"
                        pagination={{ pageSize: 20 }}
                    />
                </Card>
            )
        },
        {
            key: '4',
            label: <span><FileTextOutlined />更新日志</span>,
            children: (
                <Card title="系统更新日志" extra={
                    updateLogs.length > 0 && (
                        <Text type="secondary">共 {updateLogs.length} 个版本</Text>
                    )
                }>
                    {updateLogs.length > 0 ? (
                        <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
                            <div style={{ flex: 1, minHeight: 400, overflowY: 'auto' }}>
                                <ReactMarkdown>
                                    {updateLogs[currentLogPage - 1]?.content || ''}
                                </ReactMarkdown>
                            </div>
                            <div style={{ marginTop: 24, textAlign: 'center', borderTop: '1px solid #f0f0f0', paddingTop: 16 }}>
                                <Pagination 
                                    current={currentLogPage} 
                                    total={updateLogs.length} 
                                    pageSize={1}
                                    onChange={page => setCurrentLogPage(page)}
                                    showQuickJumper={false}
                                    showSizeChanger={false}
                                    itemRender={(page, type, originalElement) => {
                                        if (type === 'page') {
                                            return <a>{updateLogs[page - 1]?.version}</a>;
                                        }
                                        return originalElement;
                                    }}
                                />
                            </div>
                        </div>
                    ) : (
                        <Empty description="暂无更新日志" />
                    )}
                </Card>
            )
        }
    ];

    return (
        <Form form={form} layout="vertical">
        <div>
            <Title level={3}>系统设置</Title>
            <Tabs
                defaultActiveKey="1"
                items={items}
                onChange={(key) => {
                    if (key === '3') fetchLogs();
                }}
            />
        </div>
        </Form>
    );
};

export default SystemSettings;
