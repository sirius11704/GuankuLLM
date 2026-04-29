import React, { useState, useEffect } from 'react';
import { Form, Select, Button, Card, Row, Col, Input, Space, message, Steps, Divider, List, Typography, Table, Spin, DatePicker } from 'antd';
import { 
    RobotOutlined, 
    SaveOutlined, 
    ArrowLeftOutlined, 
    FilePdfOutlined,
    CheckCircleOutlined,
    RocketOutlined,
    DownloadOutlined,
    BulbOutlined
} from '@ant-design/icons';
import dayjs from 'dayjs';
import client from '../../api/client';

const { Option } = Select;
const { TextArea } = Input;
const { Title } = Typography;

interface Project {
    id: number;
    name: string;
}

interface MonthlyEditorProps {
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

const MonthlyEditor: React.FC<MonthlyEditorProps> = ({ onBack }) => {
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
            const monthStr = values.month.format('YYYY-MM');
            const res = await client.post('/editor/monthly/structure', {
                project_id: values.project_id,
                month: monthStr
            });
            
            setReportStructure(res.data.structure);
            if (res.data.structure.length > 0) {
                setActiveSectionId(res.data.structure[0].id);
            }
            setCurrentStep(1);
        } catch (err) {
            console.error(err);
            message.error("初始化月报失败");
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

    const handleAutoGenerateFull = async () => {
        const values = configValues || configForm.getFieldsValue();
        const projectId = values.project_id;
        const monthStr = values.month.format('YYYY-MM');
        
        setLoadingAI(true);
        message.loading({ content: 'AI 正在全力生成整份月报，请稍候...', key: 'full_gen', duration: 0 });
        
        try {
            const res = await client.post('/editor/monthly/generate', {
                project_id: projectId,
                month: monthStr
            });
            
            // Map the response content to our structure
            // Assuming response is a list of objects with id/content or similar keys that match our structure
            // Or response is just the structure with filled content.
            // Let's assume the backend returns the updated structure list directly or a list of updates.
            // Based on backend service `generate_full_monthly_report` it returns `List[Dict[str, Any]]` which is the structure.
            
            if (res.data && Array.isArray(res.data.content)) {
                 setReportStructure(res.data.content);
                 message.success({ content: '月报生成完成！', key: 'full_gen' });
            } else {
                 message.warning({ content: '生成格式可能不匹配，请检查', key: 'full_gen' });
            }

        } catch (err) {
            console.error(err);
            message.error({ content: '生成失败，请重试', key: 'full_gen' });
        } finally {
            setLoadingAI(false);
        }
    };

    const handleAIPolish = async (section: ReportSection) => {
        if (!section.content) return message.warning("内容为空，无法润色");
        
        setLoadingAI(true);
        try {
            const res = await client.post('/editor/polish', {
                content: section.content,
                sub_type: 'Monthly', 
                target_audience: 'General'
            });
            
            updateSectionContent(section.id, res.data.polished_content);
            message.success("AI 润色/分析完成");
        } catch (err) {
            message.error("润色失败");
        } finally {
            setLoadingAI(false);
        }
    };

    const handleAIGenerate = async (section: ReportSection) => {
        const projectId = configForm.getFieldValue('project_id');
        const monthStr = configForm.getFieldValue('month').format('YYYY-MM');
        
        setLoadingAI(true);
        try {
            const res = await client.post('/editor/monthly/generate_section', {
                project_id: projectId,
                month: monthStr,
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
        const monthStr = values.month.format('YYYY-MM');
        const reportName = `${project?.name} - ${monthStr}月报`;

        try {
            message.loading({ content: '正在导出...', key: 'export' });
            const res = await client.post('/editor/monthly/export', {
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
        const project = projects.find(p => p.id === values.project_id);
        const monthStr = values.month.format('YYYY-MM');
        const title = `${monthStr}月报`;
        
        const contentStr = JSON.stringify(reportStructure);

        try {
            await client.post('/editor/documents', {
                project_id: values.project_id,
                module_type: 'Monthly',
                sub_type: 'Standard',
                title: `${project?.name} - ${title}`,
                content: contentStr, 
                status: 'Draft'
            });
            message.success("月报已保存");
        } catch (err) {
            message.error("保存失败");
        }
    };

    const renderConfigStep = () => (
        <Card title="月报配置" style={{ maxWidth: 800, margin: '0 auto', marginTop: 24 }}>
            <Form form={configForm} layout="vertical" initialValues={{ month: dayjs() }}>
                <Form.Item name="project_id" label="选择项目" rules={[{ required: true, message: '请选择项目' }]}>
                    <Select placeholder="请选择关联项目" showSearch optionFilterProp="children">
                        {projects.map(p => (
                            <Option key={p.id} value={p.id}>{p.name}</Option>
                        ))}
                    </Select>
                </Form.Item>

                <Form.Item name="month" label="报告月份" rules={[{ required: true, message: '请选择月份' }]}>
                    <DatePicker picker="month" style={{ width: '100%' }} />
                </Form.Item>

                <Form.Item>
                    <Button type="primary" icon={<RocketOutlined />} onClick={handleStartEditor} block size="large">
                        开始编写月报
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
                    <List
                        size="small"
                        rowKey="id"
                        dataSource={reportStructure}
                        renderItem={item => (
                            <List.Item 
                                onClick={() => handleSectionChange(item.id)}
                                style={{ 
                                    cursor: 'pointer', 
                                    backgroundColor: activeSectionId === item.id ? '#fff1f0' : 'transparent',
                                    borderRight: activeSectionId === item.id ? '3px solid #ff4d4f' : 'none',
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

                <Col span={18} style={{ height: '100%', overflowY: 'auto', padding: '0 12px' }}>
                    {activeSection ? (
                        <div style={{ paddingBottom: 40 }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
                                <Title level={4} style={{ margin: 0 }}>{activeSection.title}</Title>
                                {activeSection.type === 'rich_text' && (
                                    <Space>
                                        <Button 
                                            type="dashed" 
                                            icon={<BulbOutlined />} 
                                            onClick={() => handleAIPolish(activeSection)}
                                            disabled={loadingAI}
                                        >
                                            AI 润色/补充
                                        </Button>
                                        <Button 
                                            type="dashed" 
                                            icon={loadingAI ? <Spin /> : <RobotOutlined />} 
                                            onClick={() => handleAIGenerate(activeSection)}
                                            disabled={loadingAI}
                                        >
                                            AI 重新生成
                                        </Button>
                                    </Space>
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
                    <Title level={5} style={{ margin: 0 }}>项目月报编辑器</Title>
                </Space>
                {currentStep === 1 && (
                    <Space>
                        <Button 
                            icon={<RobotOutlined />} 
                            onClick={handleAutoGenerateFull} 
                            loading={loadingAI}
                            style={{ backgroundColor: '#f6ffed', borderColor: '#b7eb8f', color: '#52c41a' }}
                        >
                            一键生成 (AI)
                        </Button>
                        <Button icon={<DownloadOutlined />} onClick={handleExportWord}>
                            导出Word
                        </Button>
                        <Button type="primary" icon={<SaveOutlined />} onClick={handleSaveReport}>
                            保存月报
                        </Button>
                    </Space>
                )}
            </div>

            <Card bordered={false} styles={{ body: { padding: 24 } }}>
                <Steps 
                    current={currentStep} 
                    style={{ marginBottom: 24, maxWidth: 600, marginLeft: 'auto', marginRight: 'auto' }}
                    items={[
                        { title: "配置月报", icon: <FilePdfOutlined /> },
                        { title: "编写内容", icon: <CheckCircleOutlined /> }
                    ]}
                />
                
                <Divider />

                {currentStep === 0 ? renderConfigStep() : renderEditorStep()}
            </Card>
        </div>
    );
};

export default MonthlyEditor;
