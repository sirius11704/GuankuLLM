import React, { useState, useEffect } from 'react';
import { Form, Select, Button, Card, Row, Col, Input, Space, message, Steps, Divider, List, Typography, Table, Spin } from 'antd';
import { 
    RobotOutlined, 
    SaveOutlined, 
    ArrowLeftOutlined, 
    FilePdfOutlined,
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

interface SummaryEditorProps {
    onBack: () => void;
}

interface ReportSection {
    id: string;
    title: string;
    type: 'rich_text' | 'form' | 'table';
    content?: string;
    fields?: { key: string; label: string; value: string }[];
    columns?: string[];
    data?: any[];
    placeholder?: string;
    ai_prompt?: string;
}

const SummaryEditor: React.FC<SummaryEditorProps> = ({ onBack }) => {
    const [currentStep, setCurrentStep] = useState(0);
    const [projects, setProjects] = useState<Project[]>([]);
    
    const [configForm] = Form.useForm();
    
    const [reportStructure, setReportStructure] = useState<ReportSection[]>([]);
    const [activeSectionId, setActiveSectionId] = useState<string>("");
    const [loadingAI, setLoadingAI] = useState(false);
    const [configValues, setConfigValues] = useState<any>(null); // Store config values
    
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

    const handleStartEditor = async () => {
        try {
            const values = await configForm.validateFields();
            setConfigValues(values); // Save values
            const res = await client.post('/editor/summary/structure', {
                project_id: values.project_id
            });
            
            setReportStructure(res.data.structure);
            if (res.data.structure.length > 0) {
                setActiveSectionId(res.data.structure[0].id);
            }
            setCurrentStep(1);
        } catch (err) {
            console.error(err);
            message.error("初始化总结报告失败");
        }
    };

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
        
        setLoadingAI(true);
        try {
            const res = await client.post('/editor/summary/generate_section', {
                project_id: projectId,
                section_title: section.title,
                user_input: section.content
            });
            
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
        const project = projects.find(p => p.id === values.project_id);
        const reportName = `${project?.name} - 项目总结报告`;

        try {
            message.loading({ content: '正在导出...', key: 'export' });
            const res = await client.post('/editor/summary/export', {
                project_id: values.project_id,
                report_title: reportName,
                sections: reportStructure
            }, {
                responseType: 'blob'
            });
            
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
        if (!values.project_id) {
            message.error("未找到关联项目，请重新配置");
            return;
        }

        const projectId = Number(values.project_id);
        if (isNaN(projectId) || projectId <= 0) {
            message.error("无效的项目ID，请重新选择项目");
            return;
        }

        const project = projects.find(p => p.id === projectId);
        const title = "项目总结报告";
        
        const contentStr = JSON.stringify(reportStructure);

        try {
            await client.post('/editor/documents', {
                project_id: projectId,
                module_type: 'Summary',
                sub_type: 'Standard',
                title: `${project?.name || '未命名项目'} - ${title}`,
                content: contentStr, 
                status: 'Draft'
            });
            message.success("总结报告已保存");
        } catch (err: any) {
            console.error("Save error:", err);
            const msg = err.response?.data?.detail ? JSON.stringify(err.response.data.detail) : "保存失败";
            message.error(`保存失败: ${msg}`);
        }
    };

    const renderConfigStep = () => (
        <Card variant="borderless" style={{ maxWidth: 800, margin: '0 auto', marginTop: 24 }} styles={{ body: { padding: 24 } }}>
            <Form form={configForm} layout="vertical">
                <Form.Item name="project_id" label="选择项目" rules={[{ required: true, message: '请选择项目' }]}>
                    <Select placeholder="请选择关联项目" showSearch optionFilterProp="children">
                        {projects.map(p => (
                            <Option key={p.id} value={p.id}>{p.name}</Option>
                        ))}
                    </Select>
                </Form.Item>

                <Form.Item>
                    <Button type="primary" icon={<RocketOutlined />} onClick={handleStartEditor} block size="large">
                        开始编写总结
                    </Button>
                </Form.Item>
            </Form>
        </Card>
    );

    const renderEditorStep = () => {
        const activeSection = reportStructure.find(s => s.id === activeSectionId);

        return (
            <Row gutter={24} style={{ height: 'calc(100vh - 140px)' }}>
                <Col span={6} style={{ height: '100%', overflowY: 'auto', borderRight: '1px solid #f0f0f0' }}>
                    <div className="section-list">
                        {reportStructure.map(item => (
                            <div 
                                key={item.id}
                                onClick={() => handleSectionChange(item.id)}
                                style={{ 
                                    padding: '8px 12px',
                                    cursor: 'pointer', 
                                    backgroundColor: activeSectionId === item.id ? '#fff1f0' : 'transparent',
                                    borderRight: activeSectionId === item.id ? '3px solid #ff4d4f' : 'none',
                                    marginBottom: 4,
                                    transition: 'all 0.3s'
                                }}
                            >
                                <div style={{ fontWeight: activeSectionId === item.id ? 500 : 400 }}>
                                    {item.title}
                                </div>
                            </div>
                        ))}
                    </div>
                </Col>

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
                                        AI 智能编写
                                    </Button>
                                )}
                            </div>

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
                                        placeholder={activeSection.placeholder || "在此输入内容..."}
                                        style={{ fontSize: 16, lineHeight: 1.6 }}
                                        variant="outlined"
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
                                        dataSource={activeSection.data || []}
                                        rowKey={(record) => record._id || JSON.stringify(record)}
                                        columns={activeSection.columns?.map((col, idx) => ({
                                            title: col,
                                            key: `col-${idx}`,
                                            dataIndex: `col${idx+1}`,
                                            render: (text: string, record: any, index: number) => (
                                                <Input 
                                                    key={`input-${idx}-${index}`}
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
                                        size="small"
                                    />
                                    <Button 
                                        type="dashed" 
                                        block 
                                        style={{ marginTop: 8 }}
                                        onClick={() => {
                                            const newData = [...(activeSection.data || [])];
                                            const newRow: any = { _id: Date.now() + Math.random() };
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
                    <Title level={5} style={{ margin: 0 }}>项目总结报告编辑器</Title>
                </Space>
                {currentStep === 1 && (
                    <Space>
                        <Button icon={<DownloadOutlined />} onClick={handleExportWord}>
                            导出Word
                        </Button>
                        <Button type="primary" icon={<SaveOutlined />} onClick={handleSaveReport}>
                            保存总结
                        </Button>
                    </Space>
                )}
            </div>

            <Card bordered={false} styles={{ body: { padding: 24 } }}>
                <Steps 
                    current={currentStep} 
                    style={{ marginBottom: 24, maxWidth: 600, marginLeft: 'auto', marginRight: 'auto' }}
                    items={[
                        { title: "配置总结", icon: <FilePdfOutlined /> },
                        { title: "编写内容", icon: <CheckCircleOutlined /> }
                    ]}
                />
                
                <Divider />

                {currentStep === 0 ? renderConfigStep() : renderEditorStep()}
            </Card>
        </div>
    );
};

export default SummaryEditor;
