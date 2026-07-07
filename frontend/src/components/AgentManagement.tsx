import React, { useState, useEffect, useRef } from 'react';
import {
    Table, Button, Modal, Form, Input, Select, Tag, Space, Card,
    Typography, message, Popconfirm, Badge, Tooltip, List, Spin, Avatar
} from 'antd';
import {
    PlusOutlined, DeleteOutlined, EditOutlined, ReloadOutlined,
    RobotOutlined, ApiOutlined, ThunderboltOutlined, SearchOutlined,
    DownloadOutlined, SendOutlined, UserOutlined, ClearOutlined
} from '@ant-design/icons';
import client from '../api/client';

const { Text, Paragraph } = Typography;
const { TextArea } = Input;

// ─── Types ───

interface AgentData {
    id: number;
    name: string;
    role_description: string;
    agent_key: string;
    bound_mcp: string;
    skills: string[];
    is_active: boolean;
}

interface ChatMessage {
    role: 'user' | 'assistant';
    content: string;
    id: string;
}

// ─── Templates ───

const AGENT_TEMPLATES = [
    { name: '协调中枢', role_description: '任务分解/Agent调度/结果合成', agent_key: 'orchestrator', bound_mcp: 'guanku' },
    { name: '知识顾问', role_description: '通用问答/知识库检索/政策法规查询/兜底回复', agent_key: 'knowledge_consultant', bound_mcp: 'guanku' },
    { name: '项目助理', role_description: 'PMBOK项目经理：WBS/进度/流程图/甘特图/实施细则', agent_key: 'project_assistant', bound_mcp: 'guanku' },
    { name: '市场顾问', role_description: '招标匹配/商务标技术标/人员单位推荐', agent_key: 'market_advisor', bound_mcp: 'guanku' },
    { name: '造价分析师', role_description: '投资测算/预算编制/概算/结算报告', agent_key: 'cost_analyst', bound_mcp: 'guanku' },
    { name: '执行秘书', role_description: '日程推送/工作提醒/日志报送/会议纪要/公函/报告格式化', agent_key: 'executive_secretary', bound_mcp: 'guanku' },
    { name: '咨询工程师', role_description: '分析报告/咨询报告/法律法规库/注册咨询工程师全能力', agent_key: 'consulting_engineer', bound_mcp: 'guanku' },
    { name: '新媒体运营师', role_description: '宣传文案/小红书/B站/抖音运营/海报设计', agent_key: 'social_media_manager', bound_mcp: 'guanku' },
    { name: '风险分析师', role_description: '[内部] 自动风险分析/等级评估/应对建议', agent_key: 'risk_analyst', bound_mcp: 'guanku' },
    { name: '系统管理员', role_description: '[管理员] Skill安装/Agent配置/系统诊断', agent_key: 'admin', bound_mcp: 'guanku' },
];

// ─── Component ───

const AgentManagement: React.FC = () => {
    const [agents, setAgents] = useState<AgentData[]>([]);
    const [loading, setLoading] = useState(false);
    const [editModalOpen, setEditModalOpen] = useState(false);
    const [editingAgent, setEditingAgent] = useState<Partial<AgentData> | null>(null);
    const [form] = Form.useForm();

    // Chat
    const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
    const [chatInput, setChatInput] = useState('');
    const [chatLoading, setChatLoading] = useState(false);
    const [selectedAgentId, setSelectedAgentId] = useState<number | null>(null);
    const chatRef = useRef<HTMLDivElement>(null);

    // Skill search
    const [searchQuery, setSearchQuery] = useState('');
    const [searchResults, setSearchResults] = useState<string[]>([]);
    const [searchLoading, setSearchLoading] = useState(false);

    // ─── Data ───

    const loadAgents = async () => {
        setLoading(true);
        try {
            const res = await client.get('/agents/');
            setAgents(res.data);
        } catch { message.error('加载失败'); }
        finally { setLoading(false); }
    };

    useEffect(() => { loadAgents(); }, []);

    useEffect(() => {
        if (chatRef.current) chatRef.current.scrollTop = chatRef.current.scrollHeight;
    }, [chatMessages]);

    // ─── CRUD ───

    const openCreate = (tpl?: typeof AGENT_TEMPLATES[0]) => {
        setEditingAgent(null);
        form.setFieldsValue(tpl || {});
        setEditModalOpen(true);
    };

    const openEdit = (a: AgentData) => {
        setEditingAgent(a);
        form.setFieldsValue(a);
        setEditModalOpen(true);
    };

    const handleSave = async () => {
        const vals = await form.validateFields();
        try {
            if (editingAgent?.id) {
                await client.put(`/agents/${editingAgent.id}`, vals);
            } else {
                await client.post('/agents/', vals);
            }
            message.success(editingAgent?.id ? '已更新' : '已创建');
            setEditModalOpen(false);
            loadAgents();
        } catch (e: any) {
            message.error(e?.response?.data?.detail || '操作失败');
        }
    };

    const handleDelete = async (id: number) => {
        await client.delete(`/agents/${id}`);
        message.success('已删除');
        loadAgents();
    };

    // ─── Skills ───

    const handleSearch = async () => {
        if (!searchQuery.trim()) return;
        setSearchLoading(true);
        try {
            const res = await client.post('/agents/hermes/skills/search', { query: searchQuery });
            setSearchResults((res.data.stdout || '').split('\n').filter(Boolean));
        } catch { message.error('搜索失败'); }
        finally { setSearchLoading(false); }
    };

    const installSkill = async (agentId: number, skillName: string) => {
        try {
            await client.post('/agents/hermes/skills/install', { agent_id: agentId, skill_name: skillName });
            message.success(`"${skillName}" 已安装`);
            loadAgents();
        } catch { message.error('安装失败'); }
    };

    const uninstallSkill = async (agentId: number, skillName: string) => {
        try {
            await client.post('/agents/hermes/skills/uninstall', { agent_id: agentId, skill_name: skillName });
            message.success(`"${skillName}" 已卸载`);
            loadAgents();
        } catch { message.error('卸载失败'); }
    };

    // ─── Chat ───

    const sendChat = async () => {
        if (!chatInput.trim() || chatLoading || !selectedAgentId) return;
        const um: ChatMessage = { role: 'user', content: chatInput, id: String(Date.now()) };
        setChatMessages(p => [...p, um]);
        setChatInput('');
        setChatLoading(true);
        try {
            const res = await client.post('/agents/hermes/chat', { agent_id: selectedAgentId, message: chatInput });
            setChatMessages(p => [...p, { role: 'assistant', content: res.data.reply || '无回复', id: String(Date.now() + 1) }]);
        } catch {
            setChatMessages(p => [...p, { role: 'assistant', content: '请求失败，请检查 Hermes 状态', id: String(Date.now() + 1) }]);
        } finally { setChatLoading(false); }
    };

    // ─── Columns ───

    const columns = [
        {
            title: 'Agent', dataIndex: 'name', key: 'name', width: 200,
            render: (n: string, r: AgentData) => (
                <Space>
                    <Avatar icon={<RobotOutlined />} style={{ background: r.is_active ? '#52c41a' : '#d9d9d9' }} />
                    <Space direction="vertical" size={0}>
                        <Text strong>{n}</Text>
                        {r.agent_key && <Text type="secondary" style={{ fontSize: 11 }}>{r.agent_key}</Text>}
                    </Space>
                </Space>
            ),
        },
        { title: '角色', dataIndex: 'role_description', key: 'role', ellipsis: true },
        {
            title: 'MCP', dataIndex: 'bound_mcp', key: 'mcp', width: 120,
            render: (m: string) => <Tag icon={<ApiOutlined />} color="blue">{m}</Tag>,
        },
        {
            title: 'Skills', dataIndex: 'skills', key: 'skills', width: 300,
            render: (skills: string[], r: AgentData) => (
                <Space wrap size={[4, 4]}>
                    {!skills.length && <Text type="secondary">—</Text>}
                    {skills.map(s => (
                        <Tag key={s} closable color="purple" onClose={e => { e.preventDefault(); uninstallSkill(r.id, s); }}>
                            {s}
                        </Tag>
                    ))}
                </Space>
            ),
        },
        {
            title: '状态', dataIndex: 'is_active', key: 'status', width: 70,
            render: (v: boolean) => <Badge status={v ? 'success' : 'default'} text={v ? '启用' : '停用'} />,
        },
        {
            title: '操作', key: 'actions', width: 160,
            render: (_: any, r: AgentData) => (
                <Space>
                    <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(r)} />
                    <Button size="small" icon={<SearchOutlined />}
                        onClick={() => {
                            setSelectedAgentId(r.id);
                            setChatMessages([{
                                role: 'assistant',
                                content: `已选中「${r.name}」\nSkills: ${r.skills.length ? r.skills.join(', ') : '无'}\n\n告诉我你需要什么功能，我帮你搜索和安装 Skills。`,
                                id: 'init',
                            }]);
                        }}
                        title="AI 助手" />
                    <Popconfirm title="删除？" onConfirm={() => handleDelete(r.id)}>
                        <Button size="small" danger icon={<DeleteOutlined />} />
                    </Popconfirm>
                </Space>
            ),
        },
    ];

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {/* Toolbar */}
            <Card size="small">
                <Space>
                    <Button type="primary" icon={<PlusOutlined />} onClick={() => openCreate()}>新建</Button>
                    <Select placeholder="从模板创建..." style={{ width: 200 }} allowClear
                        onSelect={(_v, o: any) => openCreate(AGENT_TEMPLATES.find(t => t.name === o.value))}
                        options={AGENT_TEMPLATES.map(t => ({ label: t.name, value: t.name }))} />
                    <Button icon={<ReloadOutlined />} onClick={loadAgents} />
                </Space>
            </Card>

            <div style={{ display: 'flex', gap: 12 }}>
                {/* Table */}
                <div style={{ flex: 1, minWidth: 0 }}>
                    <Table columns={columns} dataSource={agents} rowKey="id" loading={loading}
                        size="middle" pagination={{ pageSize: 10 }} />
                </div>

                {/* Right panel */}
                <div style={{ width: 360, display: 'flex', flexDirection: 'column', gap: 12, flexShrink: 0 }}>
                    {/* Skill search */}
                    <Card size="small" title={<Space><ThunderboltOutlined />Skill 搜索</Space>}>
                        <Space.Compact style={{ width: '100%' }}>
                            <Input placeholder="搜索 ClawHub/GitHub..." value={searchQuery}
                                onChange={e => setSearchQuery(e.target.value)} onPressEnter={handleSearch} />
                            <Button icon={<SearchOutlined />} loading={searchLoading} onClick={handleSearch} />
                        </Space.Compact>
                        {searchResults.length > 0 && (
                            <List size="small" style={{ maxHeight: 180, overflow: 'auto', marginTop: 8 }}
                                dataSource={searchResults}
                                renderItem={(item: string) => (
                                    <List.Item actions={selectedAgentId ? [
                                        <Button size="small" type="link" icon={<DownloadOutlined />}
                                            onClick={() => installSkill(selectedAgentId, item.split(/[\s\-]+/)[0])} />
                                    ] : undefined}>
                                        <Text style={{ fontSize: 12 }}>{item}</Text>
                                    </List.Item>
                                )} />
                        )}
                    </Card>

                    {/* AI Chat */}
                    <Card size="small" title={<Space><RobotOutlined />Agent 助手</Space>}
                        extra={<Button size="small" icon={<ClearOutlined />} onClick={() => setChatMessages([])} />}
                        bodyStyle={{ padding: 0, flex: 1, display: 'flex', flexDirection: 'column' }}
                        style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 300 }}>
                        {!selectedAgentId ? (
                            <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#999', flexDirection: 'column', gap: 8 }}>
                                <RobotOutlined style={{ fontSize: 28 }} />
                                <Text type="secondary">点击 Agent 行的 🔍 开始</Text>
                            </div>
                        ) : (
                            <>
                                <div ref={chatRef} style={{ flex: 1, overflow: 'auto', padding: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
                                    {chatMessages.map(m => (
                                        <div key={m.id} style={{ display: 'flex', flexDirection: m.role === 'user' ? 'row-reverse' : 'row', gap: 6 }}>
                                            <Avatar size="small" icon={m.role === 'user' ? <UserOutlined /> : <RobotOutlined />}
                                                style={{ background: m.role === 'user' ? '#1677ff' : '#52c41a', flexShrink: 0 }} />
                                            <div style={{
                                                background: m.role === 'user' ? '#e6f4ff' : '#f6ffed',
                                                padding: '6px 10px', borderRadius: 10,
                                                maxWidth: '85%', whiteSpace: 'pre-wrap', fontSize: 12,
                                                border: `1px solid ${m.role === 'user' ? '#91caff' : '#b7eb8f'}`,
                                            }}>{m.content}</div>
                                        </div>
                                    ))}
                                    {chatLoading && <Spin size="small" style={{ alignSelf: 'center' }} />}
                                </div>
                                <div style={{ padding: 8, borderTop: '1px solid #f0f0f0' }}>
                                    <Space.Compact style={{ width: '100%' }}>
                                        <TextArea placeholder="帮我搜索、安装 Skills..." autoSize={{ minRows: 1, maxRows: 3 }}
                                            value={chatInput} onChange={e => setChatInput(e.target.value)}
                                            onPressEnter={e => { if (!e.shiftKey) { e.preventDefault(); sendChat(); } }} />
                                        <Button type="primary" icon={<SendOutlined />} loading={chatLoading} onClick={sendChat} />
                                    </Space.Compact>
                                </div>
                            </>
                        )}
                    </Card>
                </div>
            </div>

            {/* Modal */}
            <Modal title={editingAgent?.id ? '编辑 Agent' : '新建 Agent'} open={editModalOpen}
                onOk={handleSave} onCancel={() => setEditModalOpen(false)} width={520}>
                <Form form={form} layout="vertical">
                    <Form.Item name="name" label="名称" rules={[{ required: true }]}>
                        <Input />
                    </Form.Item>
                    <Form.Item name="role_description" label="角色描述">
                        <TextArea rows={2} />
                    </Form.Item>
                    <Form.Item name="agent_key" label="Agent Key">
                        <Input placeholder="对应 AGENT_MAP 中的 key" />
                    </Form.Item>
                    <Form.Item name="bound_mcp" label="绑定 MCP">
                        <Input placeholder="guanku" />
                    </Form.Item>
                    <Form.Item name="is_active" label="状态">
                        <Select options={[{ label: '启用', value: true }, { label: '停用', value: false }]} />
                    </Form.Item>
                </Form>
            </Modal>
        </div>
    );
};

export default AgentManagement;
