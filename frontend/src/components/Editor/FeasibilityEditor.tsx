import React, { useState, useEffect } from 'react';
import { Button, Card, Col, Divider, Form, Input, List, Radio, Row, Select, Space, Spin, Steps, Table, Typography, message } from 'antd';
import { 
    RobotOutlined, 
    SaveOutlined, 
    ArrowLeftOutlined, 
    FileTextOutlined, 
    CheckCircleOutlined,
    RocketOutlined,
    DownloadOutlined
} from '@ant-design/icons';
import client from '../../api/client';

const { Option } = Select;
const { TextArea } = Input;
const { Title } = Typography;

interface Project {
    id: number;
    name: string;
}

interface FeasibilityEditorProps {
    onBack: () => void;
}

// Data types for the report structure
interface ReportSection {
    id: string;
    title: string;
    type: 'rich_text' | 'form' | 'table';
    content?: string; // For text
    fields?: { key: string; label: string; value: string }[]; // For form
    columns?: string[]; // For table
    data?: any[]; // For table
    placeholder?: string;
    ai_prompt?: string;
}

const FeasibilityEditor: React.FC<FeasibilityEditorProps> = ({ onBack }) => {
    const [currentStep, setCurrentStep] = useState(0);
    const [projects, setProjects] = useState<Project[]>([]);
    
    // Config State
    const [configForm] = Form.useForm();
    
    // Editor State
    const [reportStructure, setReportStructure] = useState<ReportSection[]>([]);
    const [activeSectionId, setActiveSectionId] = useState<string>("");
    const [loadingAI, setLoadingAI] = useState(false);
    const [configValues, setConfigValues] = useState<any>(null); // Store config values
    
    // Fetch Projects on Mount
    useEffect(() => {
        const fetchProjects = async () => {
            try {
                const res = await client.get('/projects/');
                setProjects(res.data);
            } catch (err) {
                message.error("无法加载项目列表");
            }
        };
        fetchProjects();
    }, []);

    // --- Step 1: Configuration Handlers ---

    const handleStartEditor = async () => {
        try {
            const values = await configForm.validateFields();
            const res = await client.post('/editor/feasibility/structure', {
                project_id: values.project_id,
                report_type: values.report_type,
                link_project: values.link_project
            });
            
            setReportStructure(res.data.structure);
            if (res.data.structure.length > 0) {
                setActiveSectionId(res.data.structure[0].id);
            }
            setCurrentStep(1);
        } catch (err) {
            console.error(err);
            message.error("初始化报告失败，请检查配置");
        }
    };

    // --- Step 2: Editor Handlers ---

    const handleSectionChange = (sectionId: string) => {
        setActiveSectionId(sectionId);
    };

    const updateSectionContent = (id: string, newContent: any, fieldKey?: string) => {
        setReportStructure(prev => prev.map(section => {
            if (section.id !== id) return section;

            if (section.type === 'rich_text') {
                return { ...section, content: newContent };
            } else if (section.type === 'form' && fieldKey) {
                const newFields = section.fields?.map(f => 
                    f.key === fieldKey ? { ...f, value: newContent } : f
                );
                return { ...section, fields: newFields };
            } else if (section.type === 'table') {
                return { ...section, data: newContent };
            }
            return section;
        }));
    };

    const handleAIGenerate = async (section: ReportSection) => {
        const projectId = configForm.getFieldValue('project_id');
        const reportType = configForm.getFieldValue('report_type');
        
        setLoadingAI(true);
        try {
            const res = await client.post('/editor/feasibility/generate_section', {
                project_id: projectId,
                report_type: reportType,
                section_title: section.title,
                user_input: section.content // Use current content as context/keyword
            });
            
            // Append or Replace? Let's Append for now if not empty
            const generated = res.data.content;
            const current = section.content || "";
            const newContent = current ? current + "\n\n" + generated : generated;
            
            updateSectionContent(section.id, newContent);
            message.success("AI 内容已生成");
        } catch (err) {
            message.error("生成失败");
        } finally {
            setLoadingAI(false);
        }
    };

    const handleExportWord = async () => {
        const values = configForm.getFieldsValue();
        const title = values.report_type === 'Simple' ? '简易可行性研究报告' : '标准可行性研究报告';
        const reportName = `${projects.find(p=>p.id===values.project_id)?.name} - ${title}`;

        try {
            message.loading({ content: '正在导出...', key: 'export' });
            const res = await client.post('/editor/feasibility/export', {
                project_id: values.project_id,
                report_title: reportName,
                sections: reportStructure
            }, {
                responseType: 'blob'
            });
            
            // Trigger download
            const url = window.URL.createObjectURL(new Blob([res.data]));
            const link = document.createElement('a');
            link.href = url;
            link.setAttribute('download', `${reportName}.docx`);
            document.body.appendChild(link);
            link.click();
            link.remove();
            
            message.success({ content: '导出成功', key: 'export' });
        } catch (err) {
            console.error(err);
            message.error({ content: '导出失败', key: 'export' });
        }
    };

    const handleSaveReport = async () => {
        const values = configValues || configForm.getFieldsValue();
        const title = values.report_type === 'Simple' ? '简易可行性研究报告' : '标准可行性研究报告';
        
        // Serialize structure to string for storage (or use a dedicated JSON field in DB)
        // Here we just store it as a JSON string in 'content'
        const contentStr = JSON.stringify(reportStructure);

        try {
            await client.post('/editor/documents', {
                project_id: values.project_id,
                module_type: 'Feasibility',
                sub_type: values.report_type,
                title: `${projects.find(p=>p.id===values.project_id)?.name} - ${title}`,
                content: contentStr, 
                status: 'Draft'
            });
            message.success("报告已保存");
        } catch (err) {
            message.error("保存失败");
        }
    };

    // --- Renders ---

    const renderConfigStep = () => (
        <Card title="报告初始化配置" style={{ maxWidth: 800, margin: '0 auto', marginTop: 24 }}>
            <Form form={configForm} layout="vertical" initialValues={{ report_type: 'Simple', link_project: true }}>
                <Form.Item name="project_id" label="选择项目" rules={[{ required: true, message: '请选择项目' }]}>
                    <Select placeholder="请选择关联项目" showSearch optionFilterProp="children">
                        {projects.map(p => (
                            <Option key={p.id} value={p.id}>{p.name}</Option>
                        ))}
                    </Select>
                </Form.Item>

                <Form.Item name="report_type" label="报告类型" rules={[{ required: true }]}>
                    <Radio.Group buttonStyle="solid">
                        <Radio.Button value="Simple">简易报告 (内部审批)</Radio.Button>
                        <Radio.Button value="Standard">标准报告 (政府评审)</Radio.Button>
                    </Radio.Group>
                </Form.Item>
                
                <div style={{ color: '#666', marginBottom: 24, fontSize: 13 }}>
                    <ul>
                        <li><b>简易报告</b>：侧重项目基本情况、实施方案、进度安排、绩效目标和经费预算。</li>
                        <li><b>标准报告</b>：涵盖概述、背景、需求、选址、方案、运营、投融资、风险等全要素。</li>
                    </ul>
                </div>

                <Form.Item name="link_project" label="数据链接模式">
                    <Radio.Group>
                        <Radio value={true}>链接项目数据 (自动提取信息)</Radio>
                        <Radio value={false}>独立编辑模式 (手动输入)</Radio>
                    </Radio.Group>
                </Form.Item>

                <Form.Item>
                    <Button type="primary" icon={<RocketOutlined />} onClick={handleStartEditor} block size="large">
                        开始编写报告
                    </Button>
                </Form.Item>
            </Form>
        </Card>
    );

    const renderEditorStep = () => {
        const activeSection = reportStructure.find(s => s.id === activeSectionId);

        return (
            <Row gutter={24} style={{ height: 'calc(100vh - 140px)' }}>
                {/* Left: Outline */}
                <Col span={6} style={{ height: '100%', overflowY: 'auto', borderRight: '1px solid #f0f0f0' }}>
                    <List
                        size="small"
                        rowKey="id"
                        dataSource={reportStructure}
                        renderItem={item => (
                            <List.Item 
                                onClick={() => handleSectionChange(item.id)}
                                style={{ 
                                    cursor: 'pointer', 
                                    backgroundColor: activeSectionId === item.id ? '#e6f7ff' : 'transparent',
                                    borderRight: activeSectionId === item.id ? '3px solid #1890ff' : 'none',
                                    paddingLeft: 12
                                }}
                            >
                                <div style={{ fontWeight: activeSectionId === item.id ? 500 : 400 }}>
                                    {item.title}
                                </div>
                            </List.Item>
                        )}
                    />
                </Col>

                {/* Right: Content Editor */}
                <Col span={18} style={{ height: '100%', overflowY: 'auto', padding: '0 12px' }}>
                    {activeSection ? (
                        <div style={{ paddingBottom: 40 }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
                                <Title level={4} style={{ margin: 0 }}>{activeSection.title}</Title>
                                {activeSection.type === 'rich_text' && (
                                    <Button 
                                        type="dashed" 
                                        icon={loadingAI ? <Spin /> : <RobotOutlined />} 
                                        onClick={() => handleAIGenerate(activeSection)}
                                        disabled={loadingAI}
                                    >
                                        AI 智能编写本章
                                    </Button>
                                )}
                            </div>

                            {/* Dynamic Content Render */}
                            {activeSection.type === 'form' && (
                                <Form layout="vertical">
                                    {activeSection.fields?.map(field => (
                                        <Form.Item key={field.key} label={field.label}>
                                            <Input 
                                                value={field.value} 
                                                onChange={e => updateSectionContent(activeSection.id, e.target.value, field.key)} 
                                            />
                                        </Form.Item>
                                    ))}
                                </Form>
                            )}

                            {activeSection.type === 'rich_text' && (
                                <>
                                    <TextArea 
                                        value={activeSection.content}
                                        onChange={e => updateSectionContent(activeSection.id, e.target.value)}
                                        rows={15}
                                        placeholder={activeSection.placeholder || "在此输入内容，或使用上方 AI 按钮自动生成..."}
                                        style={{ fontSize: 16, lineHeight: 1.6 }}
                                    />
                                    {activeSection.content && (
                                        <div style={{ marginTop: 8, color: '#999', fontSize: 12, textAlign: 'right' }}>
                                            字数统计: {activeSection.content.length}
                                        </div>
                                    )}
                                </>
                            )}

                            {activeSection.type === 'table' && (
                                <div>
                                    <Table 
                                        dataSource={activeSection.data}
                                        rowKey={(record, index) => `row-${index}`}
                                        columns={activeSection.columns?.map((col, idx) => ({
                                            title: col,
                                            key: `col-${idx}`,
                                            dataIndex: `col${idx+1}`,
                                            render: (text: string, record: any, index: number) => (
                                                <Input 
                                                    value={text} 
                                                    variant="borderless"
                                                    onChange={e => {
                                                        const newData = [...(activeSection.data || [])];
                                                        newData[index] = { ...newData[index], [`col${idx+1}`]: e.target.value };
                                                        updateSectionContent(activeSection.id, newData);
                                                    }}
                                                />
                                            )
                                        }))}
                                        pagination={false}
                                        bordered
                                        size="small"
                                    />
                                    <Button 
                                        type="dashed" 
                                        block 
                                        style={{ marginTop: 8 }}
                                        onClick={() => {
                                            const newData = [...(activeSection.data || [])];
                                            const newRow: any = {};
                                            activeSection.columns?.forEach((_, i) => newRow[`col${i+1}`] = "");
                                            newData.push(newRow);
                                            updateSectionContent(activeSection.id, newData);
                                        }}
                                    >
                                        + 添加行
                                    </Button>
                                </div>
                            )}
                        </div>
                    ) : (
                        <div style={{ textAlign: 'center', marginTop: 100, color: '#ccc' }}>
                            请在左侧选择章节开始编辑
                        </div>
                    )}
                </Col>
            </Row>
        );
    };

    return (
        <div style={{ padding: '0 12px 24px 12px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
                <Space>
                    <Button icon={<ArrowLeftOutlined />} onClick={onBack}>
                        返回
                    </Button>
                    <Title level={5} style={{ margin: 0 }}>可行性研究报告编辑器</Title>
                </Space>
                {currentStep === 1 && (
                    <Space>
                        <Button icon={<DownloadOutlined />} onClick={handleExportWord}>
                            导出Word
                        </Button>
                        <Button type="primary" icon={<SaveOutlined />} onClick={handleSaveReport}>
                            保存报告
                        </Button>
                    </Space>
                )}
            </div>

            <Card bordered={false} styles={{ body: { padding: 24 } }}>
                <Steps 
                    current={currentStep} 
                    style={{ marginBottom: 24, maxWidth: 600, marginLeft: 'auto', marginRight: 'auto' }}
                    items={[
                        { title: "配置报告", icon: <FileTextOutlined /> },
                        { title: "编写内容", icon: <CheckCircleOutlined /> }
                    ]}
                />
                
                <Divider />

                {currentStep === 0 ? renderConfigStep() : renderEditorStep()}
            </Card>
        </div>
    );
};

export default FeasibilityEditor;
