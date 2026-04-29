import React, { useState, useEffect } from 'react';
import {
    Card,
    Row,
    Col,
    Statistic,
    Table,
    Tag,
    Tabs,
    Select,
    Button,
    message,
    Space,
    Modal,
    Form,
    Input,
    List,
    Typography,
    Divider,
    Alert,
    Grid,
} from 'antd';
import {
    WarningOutlined,
    FundViewOutlined,
    DatabaseOutlined,
    PlusOutlined,
    SyncOutlined,
    RocketOutlined,
    UserSwitchOutlined,
    CheckCircleOutlined,
    ClockCircleOutlined,
} from '@ant-design/icons';
import client from '../api/client';
import dayjs from 'dayjs';
import { useUser, UserRole } from '../context/UserContext';

const { Option } = Select;
const { Text } = Typography;
const { TextArea } = Input;
const { useBreakpoint } = Grid;

interface Project {
    id: number;
    name: string;
}

interface AssignableUser {
    id: number;
    username: string;
    full_name: string;
    role: string;
}

interface RiskRecord {
    id: number;
    project_id: number;
    project_name?: string;
    risk_type: string;
    category?: string;
    level: string;
    description: string;
    analysis_content?: string;
    suggestion?: string;
    created_at: string;
    status: string;
    engineer_response?: string;
    assignee_id?: number;
    assignee_name?: string;
    reporter_name?: string;
    approver_name?: string;
    manager_id?: number;
    manager_name?: string;
    approval_status?: string;
    approval_comment?: string;
    approval_date?: string;
    is_urged?: boolean;
    current_progress?: string;
    can_response?: boolean;
    can_approve?: boolean;
    can_assign?: boolean;
    can_urge?: boolean;
}

interface RiskLibraryItem {
    id: number;
    risk_type: string;
    level: string;
    description: string;
    source: string;
    project_id?: number;
}

const RiskSystem: React.FC = () => {
    const { currentUserRole, user } = useUser();
    const screens = useBreakpoint();
    const isMobile = !screens.md;
    const [activeTab, setActiveTab] = useState('monitor');
    const [projects, setProjects] = useState<Project[]>([]);
    const [selectedProjectId, setSelectedProjectId] = useState<number | undefined>(undefined);
    const [risks, setRisks] = useState<RiskRecord[]>([]);
    const [libraryItems, setLibraryItems] = useState<RiskLibraryItem[]>([]);
    const [loading, setLoading] = useState(false);
    const [analyzing, setAnalyzing] = useState(false);
    const [isModalVisible, setIsModalVisible] = useState(false);
    const [responseModalVisible, setResponseModalVisible] = useState(false);
    const [reviewModalVisible, setReviewModalVisible] = useState(false);
    const [assignModalVisible, setAssignModalVisible] = useState(false);
    const [currentRisk, setCurrentRisk] = useState<RiskRecord | null>(null);
    const [assignableUsers, setAssignableUsers] = useState<AssignableUser[]>([]);

    const [form] = Form.useForm();
    const [responseForm] = Form.useForm();
    const [reviewForm] = Form.useForm();
    const [assignForm] = Form.useForm();

    useEffect(() => {
        const hash = window.location.hash;
        if (hash.includes('?')) {
            const params = new URLSearchParams(hash.split('?')[1]);
            const riskId = params.get('riskId');
            const mode = params.get('mode');
            if (riskId) {
                fetchSpecificRisk(parseInt(riskId, 10), mode);
            }
        }
        fetchProjects();
    }, []);

    useEffect(() => {
        if (activeTab === 'monitor' && selectedProjectId) {
            fetchRisks(selectedProjectId);
        }
        if (activeTab === 'library') {
            fetchLibrary();
        }
    }, [activeTab, selectedProjectId]);

    const fetchProjects = async () => {
        try {
            const res = await client.get('/projects/');
            setProjects(res.data);
            if (res.data.length > 0 && !selectedProjectId) {
                const hash = window.location.hash;
                if (!hash.includes('riskId')) {
                    setSelectedProjectId(res.data[0].id);
                }
            }
        } catch {
            message.error('无法加载项目列表');
        }
    };

    const fetchRisks = async (projectId: number) => {
        setLoading(true);
        try {
            const res = await client.get(`/risks/records/${projectId}`);
            setRisks(res.data);
        } catch {
            message.error('无法加载风险记录');
        } finally {
            setLoading(false);
        }
    };

    const fetchLibrary = async () => {
        setLoading(true);
        try {
            const res = await client.get('/risks/library');
            setLibraryItems(res.data);
        } catch {
            message.error('无法加载风险库');
        } finally {
            setLoading(false);
        }
    };

    const fetchSpecificRisk = async (id: number, mode: string | null) => {
        try {
            const res = await client.get(`/risks/${id}`);
            const targetRisk = res.data as RiskRecord;
            setSelectedProjectId(targetRisk.project_id);
            setCurrentRisk(targetRisk);
            if (mode === 'review') {
                openReviewModal(targetRisk);
            }
        } catch {
            message.error('无法加载指定风险');
        }
    };

    const handleAnalyze = async () => {
        if (!selectedProjectId) return;
        setAnalyzing(true);
        try {
            message.loading({ content: '正在进行全方位风险扫描与分析...', key: 'analyze', duration: 0 });
            const res = await client.post(`/risks/analyze/${selectedProjectId}`);
            setRisks(res.data);
            message.success({ content: '风险分析完成', key: 'analyze' });
        } catch {
            message.error({ content: '分析失败', key: 'analyze' });
        } finally {
            setAnalyzing(false);
        }
    };

    const handleAddLibraryItem = async () => {
        try {
            const values = await form.validateFields();
            await client.post('/risks/library', {
                ...values,
                source: 'User',
                project_id: selectedProjectId,
            });
            message.success('添加成功');
            setIsModalVisible(false);
            form.resetFields();
            fetchLibrary();
        } catch {
            message.error('添加失败');
        }
    };

    const highRisks = risks.filter(r => r.category === 'Alert' && r.level === '高' && r.status !== 'Closed').length;
    const mediumRisks = risks.filter(r => r.category === 'Alert' && r.level === '中' && r.status !== 'Closed').length;
    const pendingRisks = risks.filter(r => r.category === 'Alert' && r.status !== 'Closed').length;

    const openResponseModal = (risk: RiskRecord) => {
        setCurrentRisk(risk);
        responseForm.setFieldsValue({ engineer_response: risk.engineer_response || '' });
        setResponseModalVisible(true);
    };

    const submitResponse = async (action: 'draft' | 'submit') => {
        try {
            const values = await responseForm.validateFields();
            if (!currentRisk) return;
            await client.patch(`/risks/records/${currentRisk.id}`, {
                engineer_response: values.engineer_response,
                responder_id: user?.id,
                response_date: new Date().toISOString(),
                approval_status: action === 'submit' ? 'Submitted' : 'Draft',
            });
            message.success(action === 'submit' ? '汇报已上报' : '汇报已暂存');
            setResponseModalVisible(false);
            if (selectedProjectId) fetchRisks(selectedProjectId);
        } catch {
            message.error('提交失败');
        }
    };

    const openReviewModal = (risk: RiskRecord) => {
        setCurrentRisk(risk);
        reviewForm.resetFields();
        setReviewModalVisible(true);
    };

    const submitReview = async (approved: boolean) => {
        try {
            const values = await reviewForm.validateFields();
            if (!currentRisk) return;
            await client.patch(`/risks/records/${currentRisk.id}`, {
                approval_status: approved ? 'Approved' : 'Rejected',
                approval_comment: values.approval_comment,
                approval_date: new Date().toISOString(),
            });
            message.success(approved ? '审批通过，已归入已解决列表' : '已退回负责人继续整改');
            setReviewModalVisible(false);
            if (selectedProjectId) fetchRisks(selectedProjectId);
        } catch {
            message.error('审批失败');
        }
    };

    const openAssignModal = async (risk: RiskRecord) => {
        setCurrentRisk(risk);
        try {
            const res = await client.get(`/risks/${risk.id}/assignable-users`);
            setAssignableUsers(res.data || []);
            assignForm.setFieldsValue({ assignee_id: risk.assignee_id || risk.manager_id });
            setAssignModalVisible(true);
        } catch {
            message.error('无法加载项目人员');
        }
    };

    const handleAssign = async () => {
        try {
            const values = await assignForm.validateFields();
            if (!currentRisk) return;
            await client.post(`/risks/${currentRisk.id}/assign`, {
                assignee_id: values.assignee_id,
            });
            message.success('负责人已更换');
            setAssignModalVisible(false);
            if (selectedProjectId) fetchRisks(selectedProjectId);
        } catch {
            message.error('操作失败');
        }
    };

    const handleUrge = async (risk: RiskRecord) => {
        try {
            await client.post(`/risks/${risk.id}/urge`);
            message.success('已发送督办提醒');
            if (selectedProjectId) fetchRisks(selectedProjectId);
        } catch {
            message.error('操作失败');
        }
    };

    const isTriggeredRisk = (risk: RiskRecord) => risk.category === 'Alert' && risk.status !== 'Closed';
    const isResolvedRisk = (risk: RiskRecord) => risk.status === 'Closed';
    const isWarningRisk = (risk: RiskRecord) => risk.category === 'Warning' && risk.status !== 'Closed';

    const getProgressTag = (risk: RiskRecord) => {
        if (isWarningRisk(risk)) {
            return null;
        }
        const text = risk.current_progress || '未处理';
        if (text === '已完成') {
            return <Tag color="green">已完成</Tag>;
        }
        if (text === '处理中') {
            return <Tag color="orange">处理中</Tag>;
        }
        if (text === '已退回') {
            return <Tag color="red">已退回</Tag>;
        }
        if (risk.approval_status === 'Submitted') {
            return <Tag color="blue">审核中</Tag>;
        }
        return <Tag color="red">待处理</Tag>;
    };

    const renderActions = (risk: RiskRecord) => {
        if (!isTriggeredRisk(risk)) {
            return [];
        }

        const actions: React.ReactNode[] = [];

        if (currentUserRole === UserRole.PROJECT_MANAGER && risk.can_assign) {
            actions.push(
                <Button key="assign" type="link" icon={<UserSwitchOutlined />} onClick={() => openAssignModal(risk)}>
                    更换负责人
                </Button>
            );
        }

        if (currentUserRole === UserRole.ADMIN && risk.can_urge) {
            actions.push(
                <Button key="urge" type="link" disabled={risk.is_urged} onClick={() => handleUrge(risk)}>
                    {risk.is_urged ? '已督促' : '督促整改'}
                </Button>
            );
        }

        if (risk.can_response) {
            actions.push(
                <Button key="response" type="primary" onClick={() => openResponseModal(risk)}>
                    {risk.approval_status === 'Draft' ? '继续填报' : '填写汇报'}
                </Button>
            );
        } else if (currentUserRole === UserRole.PROJECT_MANAGER) {
            if (risk.can_approve) {
                actions.push(
                    <Button key="review" type="primary" onClick={() => openReviewModal(risk)}>
                        审批
                    </Button>
                );
            } else if (risk.approval_status === 'Rejected') {
                actions.push(
                    <Button key="returned" type="default" onClick={() => openReviewModal(risk)}>
                        已退回
                    </Button>
                );
            } else if (risk.approval_status === 'Submitted') {
                actions.push(
                    <Button key="waiting" disabled>
                        审核中
                    </Button>
                );
            } else {
                actions.push(
                    <Button key="todo" disabled>
                        待汇报
                    </Button>
                );
            }
        } else if (currentUserRole === UserRole.ENGINEER) {
            if (risk.approval_status === 'Submitted') {
                actions.push(<Button key="submitted" disabled>审核中</Button>);
            } else if (risk.approval_status === 'Rejected') {
                actions.push(
                    <Button key="rejected" type="default" onClick={() => openResponseModal(risk)}>
                        已退回
                    </Button>
                );
            }
        }

        return actions;
    };

    const renderAnalysisBlock = (item: RiskRecord) => {
        if (!item.analysis_content) {
            return null;
        }
        return (
            <div style={{ whiteSpace: 'pre-line', marginBottom: 8, color: '#666' }}>
                {item.analysis_content}
            </div>
        );
    };

    const renderResponseBlock = (item: RiskRecord) => {
        if (!item.engineer_response) {
            return null;
        }
        return (
            <div style={{ background: '#f6ffed', padding: 8, borderRadius: 4, border: '1px solid #b7eb8f', marginBottom: 8 }}>
                <Text type="success">汇报内容：</Text>
                <div style={{ whiteSpace: 'pre-wrap' }}>{item.engineer_response}</div>
            </div>
        );
    };

    const renderApprovalBlock = (item: RiskRecord) => {
        if (!item.approval_comment) {
            return null;
        }
        return (
            <div style={{ background: '#fff7e6', padding: 8, borderRadius: 4, border: '1px solid #ffd591', marginBottom: 8 }}>
                <Text style={{ color: '#d46b08' }}>审批意见：</Text>
                <div style={{ whiteSpace: 'pre-wrap' }}>{item.approval_comment}</div>
            </div>
        );
    };

    const renderRiskDescription = (item: RiskRecord) => (
        <div>
            <div style={{ marginBottom: 8, fontWeight: 'bold', lineHeight: 1.6 }}>{item.description}</div>
            {renderAnalysisBlock(item)}
            {isWarningRisk(item) && item.suggestion && (
                <Alert message={item.suggestion} type="info" showIcon style={{ marginBottom: 8 }} />
            )}
            {renderResponseBlock(item)}
            {renderApprovalBlock(item)}
            <div style={{ fontSize: 12, color: '#888' }}>
                <Space split={<Divider type="vertical" />} wrap>
                    {item.assignee_name && <span>负责人: {item.assignee_name}</span>}
                    {item.reporter_name && <span>汇报人: {item.reporter_name}</span>}
                    {item.approver_name && <span>审核人: {item.approver_name}</span>}
                    {item.manager_name && <span>项目经理: {item.manager_name}</span>}
                </Space>
            </div>
        </div>
    );

    const renderRiskList = (data: RiskRecord[], title: string, iconColor: string) => (
        <Card title={title} style={{ marginBottom: 24 }} bodyStyle={{ padding: isMobile ? 12 : 24 }}>
            <List
                rowKey="id"
                loading={loading}
                dataSource={data}
                renderItem={item => {
                    const actions = renderActions(item);
                    return (
                        <List.Item
                            actions={isMobile ? [] : actions}
                            style={{ alignItems: 'flex-start' }}
                        >
                            <List.Item.Meta
                                avatar={<WarningOutlined style={{ fontSize: 24, color: iconColor }} />}
                                title={
                                    <Space wrap>
                                        <Text strong>{item.risk_type}</Text>
                                        {item.category === 'Warning' && <Tag color="orange">预警</Tag>}
                                        {item.category === 'Alert' && <Tag color="red">已触发</Tag>}
                                        <Tag color={item.level === '高' ? 'red' : item.level === '中' ? 'orange' : 'blue'}>{item.level}</Tag>
                                        {getProgressTag(item)}
                                        <Text type="secondary">{dayjs(item.created_at).format('YYYY-MM-DD HH:mm')}</Text>
                                    </Space>
                                }
                                description={
                                    <div>
                                        {renderRiskDescription(item)}
                                        {isMobile && actions.length > 0 && (
                                            <div style={{ marginTop: 12 }}>
                                                <Space direction="vertical" style={{ width: '100%' }}>
                                                    {actions.map((action, index) => (
                                                        <div key={index} style={{ width: '100%' }}>{action}</div>
                                                    ))}
                                                </Space>
                                            </div>
                                        )}
                                    </div>
                                }
                            />
                        </List.Item>
                    );
                }}
                locale={{ emptyText: '暂无记录' }}
            />
        </Card>
    );

    const renderLibraryTab = () => (
        <div>
            <div style={{ marginBottom: 16, display: 'flex', justifyContent: isMobile ? 'stretch' : 'flex-end' }}>
                <Button block={isMobile} type="primary" icon={<PlusOutlined />} onClick={() => setIsModalVisible(true)}>
                    录入风险项
                </Button>
            </div>
            <Table
                dataSource={libraryItems}
                rowKey="id"
                loading={loading}
                scroll={{ x: 720 }}
                pagination={{ pageSize: 10, size: isMobile ? 'small' : 'default' }}
                columns={[
                    { title: '风险类型', dataIndex: 'risk_type', width: 150 },
                    {
                        title: '等级',
                        dataIndex: 'level',
                        width: 100,
                        render: text => <Tag color={text === '高' ? 'red' : text === '中' ? 'orange' : 'blue'}>{text}</Tag>,
                    },
                    { title: '风险描述', dataIndex: 'description' },
                    {
                        title: '来源',
                        dataIndex: 'source',
                        width: 120,
                        render: text => <Tag color={text === 'System' ? 'geekblue' : 'green'}>{text === 'System' ? '通用库' : '用户录入'}</Tag>,
                    },
                ]}
            />
        </div>
    );

    const renderMonitorTab = () => (
        <div>
            <Card style={{ marginBottom: 16 }} bodyStyle={{ padding: isMobile ? 12 : 16 }}>
                <div
                    style={{
                        display: 'flex',
                        flexDirection: isMobile ? 'column' : 'row',
                        justifyContent: 'space-between',
                        alignItems: isMobile ? 'stretch' : 'center',
                        gap: 12,
                    }}
                >
                    <div style={{ display: 'flex', flexDirection: isMobile ? 'column' : 'row', gap: 12, alignItems: isMobile ? 'stretch' : 'center' }}>
                        <span style={{ fontSize: 16, fontWeight: 'bold' }}>当前项目：</span>
                        <Select
                            style={{ width: isMobile ? '100%' : 320 }}
                            placeholder="选择项目"
                            value={selectedProjectId}
                            onChange={setSelectedProjectId}
                        >
                            {projects.map(p => (
                                <Option key={p.id} value={p.id}>{p.name}</Option>
                            ))}
                        </Select>
                    </div>
                    <Button
                        block={isMobile}
                        type="primary"
                        icon={analyzing ? <SyncOutlined spin /> : <RocketOutlined />}
                        onClick={handleAnalyze}
                        disabled={!selectedProjectId || analyzing}
                    >
                        {analyzing ? 'AI分析中...' : '立即执行风险检测'}
                    </Button>
                </div>
            </Card>

            <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
                <Col xs={12} md={12} xl={6}><Card><Statistic title="高风险" value={highRisks} valueStyle={{ color: '#cf1322' }} prefix={<WarningOutlined />} /></Card></Col>
                <Col xs={12} md={12} xl={6}><Card><Statistic title="中风险" value={mediumRisks} valueStyle={{ color: '#faad14' }} prefix={<ClockCircleOutlined />} /></Card></Col>
                <Col xs={12} md={12} xl={6}><Card><Statistic title="待处理" value={pendingRisks} valueStyle={{ color: '#1890ff' }} prefix={<FundViewOutlined />} /></Card></Col>
                <Col xs={12} md={12} xl={6}><Card><Statistic title="已检测项目数" value={projects.length} prefix={<DatabaseOutlined />} /></Card></Col>
            </Row>

            {renderRiskList(risks.filter(isTriggeredRisk), '风险提示（已触发）', '#f5222d')}
            {renderRiskList(risks.filter(isWarningRisk), '风险预警（潜在风险）', '#faad14')}
            {renderRiskList(risks.filter(isResolvedRisk), '问题已解决', '#52c41a')}
        </div>
    );

    return (
        <div style={{ padding: isMobile ? 12 : 24 }}>
            <Tabs
                activeKey={activeTab}
                onChange={setActiveTab}
                type="card"
                items={[
                    { key: 'monitor', label: <span><FundViewOutlined />风险监测</span>, children: renderMonitorTab() },
                    { key: 'library', label: <span><DatabaseOutlined />风险库管理</span>, children: renderLibraryTab() },
                ]}
            />

            <Modal title="录入新风险项" open={isModalVisible} onOk={handleAddLibraryItem} onCancel={() => setIsModalVisible(false)} width={isMobile ? '96%' : 520}>
                <Form form={form} layout="vertical">
                    <Form.Item name="risk_type" label="风险类型" rules={[{ required: true }]}> 
                        <Select>
                            <Option value="进度风险">进度风险</Option>
                            <Option value="质量风险">质量风险</Option>
                            <Option value="安全风险">安全风险</Option>
                            <Option value="成本风险">成本风险</Option>
                            <Option value="政策风险">政策风险</Option>
                        </Select>
                    </Form.Item>
                    <Form.Item name="level" label="风险等级" rules={[{ required: true }]}> 
                        <Select>
                            <Option value="高">高</Option>
                            <Option value="中">中</Option>
                            <Option value="低">低</Option>
                        </Select>
                    </Form.Item>
                    <Form.Item name="description" label="风险描述" rules={[{ required: true }]}> 
                        <TextArea rows={4} placeholder="请输入风险的具体描述..." />
                    </Form.Item>
                </Form>
            </Modal>

            <Modal
                title={currentRisk?.approval_status === 'Rejected' ? '查看退回汇报' : '风险汇报'}
                open={responseModalVisible}
                onCancel={() => setResponseModalVisible(false)}
                width={isMobile ? '96%' : 720}
                footer={[
                    <Button key="cancel" onClick={() => setResponseModalVisible(false)}>关闭</Button>,
                    <Button key="draft" onClick={() => submitResponse('draft')}>暂存</Button>,
                    <Button key="submit" type="primary" onClick={() => submitResponse('submit')}>上报</Button>,
                ]}
            >
                <p style={{ lineHeight: 1.7 }}>风险描述：<b>{currentRisk?.description}</b></p>
                {currentRisk?.approval_comment && (
                    <Alert message={`退回原因：${currentRisk.approval_comment}`} type="error" showIcon style={{ marginBottom: 16 }} />
                )}
                <Form form={responseForm} layout="vertical">
                    <Form.Item name="engineer_response" label="情况汇报" rules={[{ required: true, message: '请输入情况说明' }]}> 
                        <TextArea rows={6} placeholder="请详细说明风险现状及已采取的措施..." />
                    </Form.Item>
                </Form>
            </Modal>

            <Modal
                title="风险审批"
                open={reviewModalVisible}
                onCancel={() => setReviewModalVisible(false)}
                width={isMobile ? '96%' : 720}
                footer={[
                    <Button key="cancel" onClick={() => setReviewModalVisible(false)}>取消</Button>,
                    <Button key="reject" danger onClick={() => submitReview(false)}>审批不通过</Button>,
                    <Button key="approve" type="primary" icon={<CheckCircleOutlined />} onClick={() => submitReview(true)}>审批通过</Button>,
                ]}
            >
                <p style={{ lineHeight: 1.7 }}>风险描述：<b>{currentRisk?.description}</b></p>
                <Alert message="审批通过后，该风险将标记为问题已解决并进入已解决列表。" type="info" showIcon style={{ marginBottom: 16 }} />
                {currentRisk?.engineer_response && (
                    <div style={{ background: '#f6ffed', padding: 12, border: '1px solid #b7eb8f', borderRadius: 4, marginBottom: 16 }}>
                        <Text strong>汇报内容：</Text>
                        <div style={{ whiteSpace: 'pre-wrap', marginTop: 8 }}>{currentRisk.engineer_response}</div>
                    </div>
                )}
                <Form form={reviewForm} layout="vertical">
                    <Form.Item name="approval_comment" label="审批意见" rules={[{ required: true, message: '请输入审批意见' }]}> 
                        <TextArea rows={4} placeholder="请输入审批意见或退回原因..." />
                    </Form.Item>
                </Form>
            </Modal>

            <Modal title="更换负责人" open={assignModalVisible} onOk={handleAssign} onCancel={() => setAssignModalVisible(false)} width={isMobile ? '96%' : 560}>
                <p style={{ lineHeight: 1.7 }}>风险描述：<b>{currentRisk?.description}</b></p>
                <Form form={assignForm} layout="vertical">
                    <Form.Item name="assignee_id" label="选择负责人" rules={[{ required: true, message: '请选择负责人' }]}> 
                        <Select showSearch optionFilterProp="children" placeholder="请选择该项目人员">
                            {assignableUsers.map(u => (
                                <Option key={u.id} value={u.id}>{u.full_name || u.username} ({u.role})</Option>
                            ))}
                        </Select>
                    </Form.Item>
                </Form>
            </Modal>
        </div>
    );
};

export default RiskSystem;
