import React, { useState, useEffect, useRef } from 'react';
import {
    Drawer, Button, Input, Avatar, Space, Typography,
    Tag, Spin, message, FloatButton, Card, Tooltip
} from 'antd';
import {
    RobotOutlined, SendOutlined, ClearOutlined,
    CloseOutlined, UserOutlined, BookOutlined,
    AppstoreOutlined, ArrowRightOutlined
} from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import client from '../api/client';
import { useUser } from '../context/UserContext';

const { Text, Paragraph, Title } = Typography;
const { TextArea } = Input;

interface MessageAction {
    key: string;
    label: string;
    type?: 'primary' | 'default';
}

interface GuideModule {
    key: string;
    title: string;
    description: string;
    path: string;
}

interface AgentCategory {
    key: string;
    title: string;
    items: string[];
}

interface Message {
    role: 'user' | 'assistant' | 'system' | 'tool';
    content: string;
    id: string;
    name?: string;
    tool_call_id?: string;
    actions?: MessageAction[];
    guideModules?: GuideModule[];
    agentCategories?: AgentCategory[];
}

type AIAssistantProps = {
    open?: boolean;
    onOpenChange?: (open: boolean) => void;
    hideTrigger?: boolean;
};

const GUIDE_MODULES: GuideModule[] = [
    {
        key: 'dashboard',
        title: '工作台',
        description: '查看项目总览、待办事项、关键提醒和系统级运营信息。',
        path: '/dashboard',
    },
    {
        key: 'projects',
        title: '项目管理',
        description: '维护项目台账、进入项目详情、跟踪人员分工、进度与任务信息。',
        path: '/',
    },
    {
        key: 'query',
        title: '智能查询',
        description: '基于系统数据和知识内容进行智能问答、检索和辅助分析。',
        path: '/query',
    },
    {
        key: 'database',
        title: '知识库',
        description: '管理制度、规范、案例等知识资料，为 AI 检索和文档生成提供支撑。',
        path: '/database',
    },
    {
        key: 'documents',
        title: '文件编辑',
        description: '生成与维护公函、会议纪要、可研报告、项目规划、月报和总结等文档。',
        path: '/documents',
    },
    {
        key: 'risk',
        title: '风险预警',
        description: '进行风险识别、预警跟踪、风险填报和处置响应。',
        path: '/risk',
    },
    {
        key: 'evaluation',
        title: '后评价',
        description: '开展项目后评价分析，沉淀评价结论和改进建议。',
        path: '/evaluation',
    },
    {
        key: 'token-usage',
        title: '流量统计',
        description: '查看 AI token 使用量、余额、费用估算、趋势图和充值情况。',
        path: '/token-usage',
    },
    {
        key: 'settings',
        title: '系统设置',
        description: '管理员可维护系统配置、用户与平台级运行参数。',
        path: '/settings',
    },
];

const AGENT_CATEGORIES: AgentCategory[] = [
    {
        key: 'project',
        title: '项目管理代理',
        items: [
            '查询项目列表、项目详情、参与人员与当前状态',
            '创建项目、补充项目说明、推进项目协同工作',
            '创建任务、查询任务、更新任务状态',
        ],
    },
    {
        key: 'document',
        title: '文件编辑代理',
        items: [
            '生成公函代拟稿与管理意见',
            '生成会议纪要并保存到系统',
            '生成可行性研究报告、项目管理规划、月报、总结报告',
            '搜索已有文档并辅助整理内容',
        ],
    },
    {
        key: 'knowledge',
        title: '知识检索代理',
        items: [
            '搜索知识库条目、制度规范、案例资料',
            '结合知识内容回答业务问题并提炼重点',
        ],
    },
    {
        key: 'risk',
        title: '风险预警代理',
        items: [
            '查询项目风险、识别活跃风险',
            '创建风险记录、提交风险响应建议',
        ],
    },
    {
        key: 'contract',
        title: '合同与投资代理',
        items: [
            '查询项目合同、创建合同、更新付款信息',
            '协助开展项目投资估算与信息汇总',
        ],
    },
];

const buildWelcomeMessages = (userName?: string): Message[] => [
    {
        role: 'assistant',
        content: `您好，${userName || '用户'}！我是管库 AI 助手，类似于 OpenClaw。我可以帮您操作管理系统，比如查询项目、创建项目、搜索文档或回答专业咨询问题。请问有什么可以帮您的？`,
        id: 'welcome',
    },
    {
        role: 'assistant',
        content: '我可以向您提供：1.系统操作指南；2.系统操作代理。',
        id: 'assistant-entry',
        actions: [
            { key: 'show-guide', label: '系统操作指南', type: 'primary' },
            { key: 'show-agent', label: '系统操作代理' },
        ],
    },
];

const AIAssistant: React.FC<AIAssistantProps> = ({ open, onOpenChange, hideTrigger }) => {
    const { user } = useUser();
    const navigate = useNavigate();
    const [visible, setVisible] = useState(false);
    const [input, setInput] = useState('');
    const [messages, setMessages] = useState<Message[]>([]);
    const [loading, setLoading] = useState(false);
    const scrollRef = useRef<HTMLDivElement>(null);
    const pollingRef = useRef<Record<string, number>>({});

    const drawerOpen = typeof open === 'boolean' ? open : visible;
    const setDrawerOpen = (next: boolean) => {
        if (typeof open === 'boolean') {
            onOpenChange?.(next);
            return;
        }
        setVisible(next);
    };

    useEffect(() => {
        if (scrollRef.current) {
            scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
        }
    }, [messages, loading]);

    useEffect(() => {
        return () => {
            Object.values(pollingRef.current).forEach(t => window.clearTimeout(t));
            pollingRef.current = {};
        };
    }, []);

    useEffect(() => {
        if (messages.length === 0) {
            setMessages(buildWelcomeMessages(user?.full_name));
        }
    }, [user, messages.length]);

    const appendAssistantMessage = (message: Message) => {
        setMessages(prev => [...prev, message]);
    };

    const updateAssistantMessage = (messageId: string, content: string) => {
        setMessages(prev => prev.map(m => (m.id === messageId ? { ...m, content } : m)));
    };

    const handleQuickAction = (actionKey: string) => {
        if (actionKey === 'show-guide') {
            appendAssistantMessage({
                role: 'assistant',
                id: `guide-${Date.now()}`,
                content: '以下是系统主要功能模块说明。点击模块卡片可直接跳转到对应页面。',
                guideModules: GUIDE_MODULES,
            });
            return;
        }

        if (actionKey === 'show-agent') {
            appendAssistantMessage({
                role: 'assistant',
                id: `agent-${Date.now()}`,
                content: '以下是我当前可代理执行的工作清单，已按系统大功能分类展示。点击下方按钮后，我会先询问您具体操作方式，再开始执行。',
                agentCategories: AGENT_CATEGORIES,
                actions: [
                    { key: 'start-agent', label: '开始使用系统操作代理', type: 'primary' },
                ],
            });
            return;
        }

        if (actionKey === 'start-agent') {
            appendAssistantMessage({
                role: 'assistant',
                id: `agent-start-${Date.now()}`,
                content: '请告诉我您希望我代理执行的具体操作方式，例如：\n1. 帮我生成某项目的会议纪要\n2. 帮我查询某项目的任务和风险\n3. 帮我创建合同并补充付款信息\n我收到您的具体要求后会开始处理。',
            });
            return;
        }
    };

    const handleGuideNavigate = (module: GuideModule) => {
        appendAssistantMessage({
            role: 'assistant',
            id: `guide-nav-${Date.now()}`,
            content: `正在为您打开【${module.title}】页面，您可以在该模块继续查看和操作相关功能。`,
        });
        setDrawerOpen(false);
        navigate(module.path);
    };

    const startPollingJob = (jobId: string, messageId: string) => {
        const poll = async () => {
            try {
                const res = await client.get(`/chat/assistant/jobs/${jobId}`);
                const status = res.data?.status as string;
                const result = res.data?.result as string | undefined;
                const error = res.data?.error as string | undefined;
                const updatedAt = res.data?.updated_at as string | undefined;

                if (status === 'done') {
                    updateAssistantMessage(messageId, result || `任务已完成（Job ID: ${jobId}）。`);
                    return;
                }
                if (status === 'error') {
                    updateAssistantMessage(messageId, `任务执行失败（Job ID: ${jobId}）。\n${error || '未知错误'}`);
                    return;
                }

                const statusText = status === 'queued' ? '排队中' : status === 'running' ? '处理中' : status;
                updateAssistantMessage(messageId, `任务已受理（Job ID: ${jobId}）。\n状态：${statusText}${updatedAt ? `\n更新时间：${updatedAt}` : ''}\n\n你可以继续下发其它指令，我会在后台完成后把结果发回来。`);
            } catch (e) {
                updateAssistantMessage(messageId, `任务状态查询异常（Job ID: ${jobId}）。\n请稍后重试或刷新页面。`);
                return;
            }

            pollingRef.current[jobId] = window.setTimeout(poll, 1200);
        };

        pollingRef.current[jobId] = window.setTimeout(poll, 800);
    };

    const handleSend = async () => {
        if (!input.trim() || loading) return;

        const queryText = input;
        const userMessage: Message = {
            role: 'user',
            content: queryText,
            id: Date.now().toString(),
        };

        setMessages(prev => [...prev, userMessage]);
        setInput('');
        setLoading(true);

        try {
            const history = messages
                .filter(m => m.role === 'user' || m.role === 'assistant' || m.role === 'tool' || m.role === 'system')
                .filter(m => m.id !== 'welcome' && m.id !== 'assistant-entry')
                .map(m => ({
                    role: m.role,
                    content: m.content,
                }));

            const assistantMessageId = (Date.now() + 1).toString();
            setMessages(prev => [...prev, {
                role: 'assistant',
                content: '正在受理任务...',
                id: assistantMessageId,
            }]);

            const submitRes = await client.post('/chat/assistant/submit', {
                query: queryText,
                history,
            });

            const jobId = submitRes.data?.job_id as string | undefined;
            if (!jobId) {
                updateAssistantMessage(assistantMessageId, '任务受理失败：未返回 Job ID。');
                return;
            }

            updateAssistantMessage(assistantMessageId, `任务已受理（Job ID: ${jobId}）。\n状态：排队中\n\n你可以继续下发其它指令，我会在后台完成后把结果发回来。`);
            startPollingJob(jobId, assistantMessageId);
        } catch (error) {
            console.error('Assistant Error:', error);
            message.error('AI 助手暂时无法受理任务');
        } finally {
            setLoading(false);
        }
    };

    const clearHistory = () => {
        setMessages(buildWelcomeMessages(user?.full_name));
    };

    const renderActions = (actions?: MessageAction[]) => {
        if (!actions?.length) return null;
        return (
            <Space wrap style={{ marginTop: 12 }}>
                {actions.map(action => (
                    <Button
                        key={action.key}
                        type={action.type || 'default'}
                        icon={action.key === 'show-guide' ? <BookOutlined /> : action.key === 'show-agent' ? <AppstoreOutlined /> : <ArrowRightOutlined />}
                        onClick={() => handleQuickAction(action.key)}
                    >
                        {action.label}
                    </Button>
                ))}
            </Space>
        );
    };

    const renderGuideModules = (modules?: GuideModule[]) => {
        if (!modules?.length) return null;
        return (
            <div style={{ marginTop: 12, display: 'grid', gap: 12 }}>
                {modules.map(module => (
                    <Card
                        key={module.key}
                        size="small"
                        hoverable
                        onClick={() => handleGuideNavigate(module)}
                        style={{ borderRadius: 10, borderColor: '#d9f7be', background: '#fcfff5' }}
                    >
                        <Space direction="vertical" size={4} style={{ width: '100%' }}>
                            <Space style={{ justifyContent: 'space-between', width: '100%' }}>
                                <Text strong>{module.title}</Text>
                                <ArrowRightOutlined style={{ color: '#52c41a' }} />
                            </Space>
                            <Text type="secondary">{module.description}</Text>
                            <Text style={{ color: '#1677ff', fontSize: 12 }}>点击跳转到 {module.path}</Text>
                        </Space>
                    </Card>
                ))}
            </div>
        );
    };

    const renderAgentCategories = (categories?: AgentCategory[]) => {
        if (!categories?.length) return null;
        return (
            <div style={{ marginTop: 12, display: 'grid', gap: 12 }}>
                {categories.map(category => (
                    <Card
                        key={category.key}
                        size="small"
                        style={{ borderRadius: 10, borderColor: '#bae0ff', background: '#f8fbff' }}
                    >
                        <Space direction="vertical" size={8} style={{ width: '100%' }}>
                            <Text strong>{category.title}</Text>
                            <div style={{ paddingLeft: 4 }}>
                                {category.items.map(item => (
                                    <Paragraph key={item} style={{ marginBottom: 6 }}>
                                        • {item}
                                    </Paragraph>
                                ))}
                            </div>
                        </Space>
                    </Card>
                ))}
            </div>
        );
    };

    const renderMessage = (item: Message) => {
        const isUser = item.role === 'user';
        return (
            <div style={{
                display: 'flex',
                flexDirection: isUser ? 'row-reverse' : 'row',
                marginBottom: 16,
                padding: '0 8px'
            }}>
                <Avatar
                    icon={isUser ? <UserOutlined /> : <RobotOutlined />}
                    style={{ backgroundColor: isUser ? '#1677ff' : '#52c41a', flexShrink: 0 }}
                />
                <div style={{
                    maxWidth: '80%',
                    margin: isUser ? '0 12px 0 0' : '0 0 0 12px',
                    backgroundColor: isUser ? '#e6f4ff' : '#f6ffed',
                    padding: '12px 14px',
                    borderRadius: 12,
                    border: `1px solid ${isUser ? '#91caff' : '#b7eb8f'}`
                }}>
                    <Paragraph style={{ marginBottom: 0, whiteSpace: 'pre-wrap' }}>
                        {item.content}
                    </Paragraph>
                    {renderActions(item.actions)}
                    {renderGuideModules(item.guideModules)}
                    {renderAgentCategories(item.agentCategories)}
                </div>
            </div>
        );
    };

    return (
        <>
            {!hideTrigger && (
                <FloatButton
                    icon={<RobotOutlined />}
                    type="primary"
                    style={{ right: 24, bottom: 24, width: 56, height: 56 }}
                    onClick={() => setDrawerOpen(true)}
                    tooltip={<div>AI 助手</div>}
                />
            )}

            <Drawer
                title={
                    <Space>
                        <RobotOutlined style={{ color: '#52c41a' }} />
                        <span>管库 AI 助手</span>
                        <Tag color="green">智能代理</Tag>
                    </Space>
                }
                placement="right"
                size="large"
                onClose={() => setDrawerOpen(false)}
                open={drawerOpen}
                extra={
                    <Space>
                        <Tooltip title="清除对话内容">
                            <Button icon={<ClearOutlined />} onClick={clearHistory} size="small" />
                        </Tooltip>
                        <Button icon={<CloseOutlined />} onClick={() => setDrawerOpen(false)} type="text" />
                    </Space>
                }
                footer={
                    <div style={{ padding: '8px 0' }}>
                        <Space direction="vertical" size={8} style={{ width: '100%' }}>
                            <Card size="small" style={{ background: '#fafafa', borderRadius: 10 }}>
                                <Space direction="vertical" size={2} style={{ width: '100%' }}>
                                    <Title level={5} style={{ margin: 0 }}>快捷入口</Title>
                                    <Space wrap>
                                        <Button icon={<BookOutlined />} onClick={() => handleQuickAction('show-guide')}>系统操作指南</Button>
                                        <Button icon={<AppstoreOutlined />} onClick={() => handleQuickAction('show-agent')}>系统操作代理</Button>
                                    </Space>
                                </Space>
                            </Card>
                            <Space.Compact style={{ width: '100%' }}>
                                <TextArea
                                    placeholder="输入您的指令，如：帮我生成某项目的会议纪要..."
                                    autoSize={{ minRows: 1, maxRows: 4 }}
                                    value={input}
                                    onChange={e => setInput(e.target.value)}
                                    onPressEnter={(e) => {
                                        if (!e.shiftKey) {
                                            e.preventDefault();
                                            handleSend();
                                        }
                                    }}
                                />
                                <Button
                                    type="primary"
                                    icon={<SendOutlined />}
                                    onClick={handleSend}
                                    loading={loading}
                                    style={{ height: 'auto' }}
                                >
                                    发送
                                </Button>
                            </Space.Compact>
                            <div style={{ textAlign: 'center' }}>
                                <Text type="secondary" style={{ fontSize: 12 }}>
                                    AI 助手可以直接执行系统操作，请注意检查结果
                                </Text>
                            </div>
                        </Space>
                    </div>
                }
            >
                <div
                    ref={scrollRef}
                    style={{
                        height: '100%',
                        overflowY: 'auto',
                        padding: '8px 0',
                        display: 'flex',
                        flexDirection: 'column'
                    }}
                >
                    {messages.map(m => (
                        <React.Fragment key={m.id}>
                            {renderMessage(m)}
                        </React.Fragment>
                    ))}
                    {loading && messages[messages.length - 1]?.role === 'user' && (
                        <div style={{ padding: '0 48px', marginBottom: 16 }}>
                            <Spin size="small" />
                        </div>
                    )}
                </div>
            </Drawer>
        </>
    );
};

export default AIAssistant;
