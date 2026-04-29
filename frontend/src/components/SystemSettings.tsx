import React, { useEffect, useState } from 'react';
import { Tabs, Form, Input, Button, Select, message, Card, Table, Tag, Typography, Space, Alert, Pagination, Empty } from 'antd';
import { SettingOutlined, TeamOutlined, MonitorOutlined, SaveOutlined, FileTextOutlined } from '@ant-design/icons';
import client from '../api/client';
import UserManagement from './UserManagement';
import dayjs from 'dayjs';
import ReactMarkdown from 'react-markdown';

const { Title, Text } = Typography;
const { Option } = Select;

interface SystemConfig {
    active_model: string;
    deepseek_api_key: string;
    deepseek_base_url: string;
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
    const [form] = Form.useForm();
    const activeModel = Form.useWatch('active_model', form);

    const fetchConfig = async () => {
        try {
            const res = await client.get('/system/config');
            setConfig(res.data);
            form.setFieldsValue(res.data);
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

    const handleSaveConfig = async (values: SystemConfig) => {
        setLoading(true);
        try {
            await client.post('/system/config', values);
            message.success("系统配置已更新");
        } catch (err) {
            message.error("保存失败");
        } finally {
            setLoading(false);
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
                    <Form form={form} layout="vertical" onFinish={handleSaveConfig}>
                        <Form.Item name="active_model" label="当前生效模型" rules={[{ required: true }]}>
                            <Select>
                                <Option value="deepseek">项目咨询-蒸馏 (DeepSeek)</Option>
                                <Option value="qwen">通义-蒸馏 (Qwen3.5-Plus)</Option>
                            </Select>
                        </Form.Item>
                        
                        <div style={{ color: '#999', marginBottom: 24 }}>
                            * API 密钥及服务地址已由服务器统一托管，如需修改请联系管理员。
                        </div>

                        <Form.Item>
                            <Button type="primary" htmlType="submit" icon={<SaveOutlined />} loading={loading}>
                                保存配置
                            </Button>
                        </Form.Item>
                    </Form>
                </Card>
            )
        },
        {
            key: '2',
            label: <span><TeamOutlined />人员库管理</span>,
            children: <UserManagement />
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
    );
};

export default SystemSettings;
