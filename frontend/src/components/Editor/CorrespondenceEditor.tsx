import React, { useState, useEffect } from 'react';
import { Form, Select, Input, Radio, Button, Card, Space, message, Alert, Row, Col, Tabs, Empty, DatePicker } from 'antd';
import { RobotOutlined, EditOutlined, SaveOutlined, ArrowLeftOutlined, FileTextOutlined, BulbOutlined, EyeOutlined } from '@ant-design/icons';
import client from '../../api/client';
import dayjs from 'dayjs';

const { Option } = Select;
const { TextArea } = Input;
const { TabPane } = Tabs;

interface Project {
    id: number;
    name: string;
    construction_unit_name?: string;
    participating_units?: any[];
}

interface CorrespondenceEditorProps {
    onBack: () => void;
    editDocument?: any;
    onSaveSuccess?: () => void;
}

const CorrespondenceEditor: React.FC<CorrespondenceEditorProps> = ({ onBack, editDocument, onSaveSuccess }) => {
    const [projects, setProjects] = useState<Project[]>([]);
    const [loading, setLoading] = useState(false);
    const [suggestions, setSuggestions] = useState<string>("");
    const [content, setContent] = useState<string>(editDocument?.content || "");
    const [activeTab, setActiveTab] = useState('requirement');
    const [form] = Form.useForm();
    const [isReadOnly, setIsReadOnly] = useState(false);

    // Form Watchers
    const subType = Form.useWatch('sub_type', form);

    useEffect(() => {
        fetchProjects();
        if (editDocument) {
            form.setFieldsValue({
                project_id: editDocument.project_id,
                sub_type: editDocument.sub_type,
                target_audience: editDocument.target_audience,
                description: "编辑模式 - " + editDocument.title,
                sender: editDocument.sender,
                receiver: editDocument.receiver,
                doc_date: dayjs(editDocument.doc_date) || dayjs()
            });
            if (editDocument.status === 'Submitted' || editDocument.status === 'Archived') {
                setIsReadOnly(true);
            }
        } else {
            // Set defaults
            form.setFieldsValue({
                sender: '北京诺士诚国际工程项目管理有限公司', // Default for Opinion
                doc_date: dayjs()
            });
        }
    }, [editDocument]);

    const fetchProjects = async () => {
        try {
            const res = await client.get('/projects/');
            setProjects(res.data);
        } catch (err) {
            message.error("无法加载项目列表");
        }
    };

    const handleProjectChange = async (projectId: number) => {
        // Fetch project details to set default sender/receiver
        try {
            const res = await client.get(`/projects/${projectId}`);
            const project = res.data;
            const subType = form.getFieldValue('sub_type');
            
            if (subType === 'Draft') {
                form.setFieldsValue({ 
                    sender: project.construction_unit_name || '建设单位',
                    receiver: '' // User to fill
                });
            } else {
                form.setFieldsValue({ 
                    sender: '北京诺士诚国际工程项目管理有限公司',
                    receiver: project.construction_unit_name || '' 
                });
            }
        } catch (err) {
            console.error(err);
        }
    };

    const handleGetSuggestions = async () => {
        const values = form.getFieldsValue();
        if (!values.project_id || !values.sub_type || !values.description) {
            return message.warning("请完善项目、类型和内容描述");
        }

        setLoading(true);
        try {
            const res = await client.post('/editor/suggestions', {
                project_id: values.project_id,
                sub_type: values.sub_type,
                target_audience: values.target_audience,
                description: values.description,
                sender: values.sender,
                receiver: values.receiver,
                doc_date: values.doc_date ? values.doc_date.format('YYYY-MM-DD') : dayjs().format('YYYY-MM-DD')
            });
            setSuggestions(res.data.suggestion);
            message.success("AI 建议已生成");
            setActiveTab('suggestion'); // Auto switch to suggestion tab
        } catch (err) {
            message.error("生成建议失败");
        } finally {
            setLoading(false);
        }
    };

    const handlePolish = async () => {
        if (!content) return message.warning("编辑器内容为空");
        
        const values = form.getFieldsValue();
        setLoading(true);
        try {
            const res = await client.post('/editor/polish', {
                content: content,
                sub_type: values.sub_type,
                target_audience: values.target_audience,
                sender: values.sender,
                receiver: values.receiver
            });
            setContent(res.data.polished_content);
            message.success("AI 润色完成");
        } catch (err) {
            message.error("润色失败");
        } finally {
            setLoading(false);
        }
    };

    const handleSave = async () => {
        if (!content) return message.warning("内容为空");
        const values = form.getFieldsValue();
        
        // Construct standard title
        const title = `${values.sub_type === 'Draft' ? '代拟稿' : '管理意见'} - ${values.sender} - ${dayjs().format('YYYYMMDD')}`;

        try {
            if (editDocument) {
                await client.patch(`/editor/documents/${editDocument.id}`, {
                    title: title, 
                    content: content,
                    status: 'Archived', // Save as Archived directly based on requirement "click save... list shows correct name... update time is send time"
                    updated_at: new Date().toISOString(),
                    sender: values.sender,
                    receiver: values.receiver,
                    doc_date: values.doc_date ? values.doc_date.toISOString() : new Date().toISOString()
                });
                message.success("文档已存档");
            } else {
                await client.post('/editor/documents', {
                    project_id: values.project_id,
                    module_type: 'Letter',
                    sub_type: values.sub_type,
                    target_audience: values.target_audience,
                    title: title,
                    content: content,
                    status: 'Archived',
                    sender: values.sender,
                    receiver: values.receiver,
                    doc_date: values.doc_date ? values.doc_date.toISOString() : new Date().toISOString()
                });
                message.success("文档已存档");
            }
            if (onSaveSuccess) onSaveSuccess();
        } catch (err) {
            message.error("保存失败");
        }
    };

    // Helper to parse suggestions
    const parseSuggestions = (text: string) => {
        const separator = "===编写提纲===";
        if (text.includes(separator)) {
            const parts = text.split(separator);
            return {
                analysis: parts[0].trim(),
                template: parts[1].trim()
            };
        }
        return { analysis: text, template: text }; // Fallback
    };

    const handleCopySuggestions = () => {
        const { template } = parseSuggestions(suggestions);
        setContent(template);
        message.success("已复制编写提纲到编辑器");
    };

    const parsedSuggestions = suggestions ? parseSuggestions(suggestions) : null;

    return (
        <div style={{ padding: '0 12px 24px 12px' }}>
            <div style={{ marginBottom: 16 }}>
                <Button icon={<ArrowLeftOutlined />} onClick={onBack}>
                    返回模块选择
                </Button>
            </div>
            
            <Row gutter={24}>
                {/* Left Column: AI Assistant (Tabs) */}
                <Col span={9}>
                    <Card bordered={false} bodyStyle={{ padding: '0 16px 16px' }}>
                        <Tabs activeKey={activeTab} onChange={setActiveTab}>
                            <TabPane 
                                tab={<span><FileTextOutlined />需求配置</span>} 
                                key="requirement"
                            >
                                <Form form={form} layout="vertical">
                                    <Form.Item name="project_id" label="关联项目" rules={[{ required: true }]}>
                                        <Select placeholder="请选择项目" showSearch optionFilterProp="children" onChange={handleProjectChange} disabled={isReadOnly}>
                                            {projects.map(p => (
                                                <Option key={p.id} value={p.id}>{p.name}</Option>
                                            ))}
                                        </Select>
                                    </Form.Item>

                                    <Form.Item name="sub_type" label="公函类型" rules={[{ required: true }]}>
                                        <Radio.Group buttonStyle="solid" disabled={isReadOnly}>
                                            <Radio.Button value="Draft">代拟稿</Radio.Button>
                                            <Radio.Button value="Opinion">管理意见</Radio.Button>
                                        </Radio.Group>
                                    </Form.Item>

                                    <Row gutter={16}>
                                        <Col span={12}>
                                            <Form.Item name="sender" label="发文单位" rules={[{ required: true }]}>
                                                 <Input disabled={isReadOnly} />
                                            </Form.Item>
                                        </Col>
                                        <Col span={12}>
                                            <Form.Item name="receiver" label="收文单位" rules={[{ required: true }]}>
                                                <Input disabled={isReadOnly} />
                                            </Form.Item>
                                        </Col>
                                    </Row>
                                    
                                    <Form.Item name="doc_date" label="发文日期" rules={[{ required: true }]}>
                                        <DatePicker style={{ width: '100%' }} disabled={isReadOnly} />
                                    </Form.Item>

                                    {subType === 'Draft' && (
                                        <Form.Item name="target_audience" label="发送对象/场景" rules={[{ required: true }]}>
                                            <Select placeholder="请选择发送对象" disabled={isReadOnly}>
                                                <Option value="Superior">向上级单位汇报</Option>
                                                <Option value="Peer">向平级单位说明</Option>
                                                <Option value="Subordinate">向下级单位下发工作</Option>
                                            </Select>
                                        </Form.Item>
                                    )}

                                    <Form.Item name="description" label="内容描述" rules={[{ required: true }]} help="简要描述公函的核心意图、主要事项或需要解决的问题。">
                                        <TextArea rows={6} placeholder="例如：关于申请拨付2024年度第一批工程进度款的请示..." disabled={isReadOnly} />
                                    </Form.Item>

                                    {!isReadOnly && (
                                        <Button type="primary" icon={<RobotOutlined />} onClick={handleGetSuggestions} loading={loading} block size="large">
                                            获取 AI 编写建议
                                        </Button>
                                    )}
                                </Form>
                            </TabPane>
                            
                            <TabPane 
                                tab={<span><BulbOutlined />AI 建议</span>} 
                                key="suggestion"
                            >
                                {parsedSuggestions ? (
                                    <>
                                        <Alert
                                            message="编写分析与建议"
                                            description={<div style={{ whiteSpace: 'pre-wrap', fontSize: '13px' }}>{parsedSuggestions.analysis}</div>}
                                            type="success"
                                            showIcon
                                            style={{ marginBottom: 16 }}
                                        />
                                        <Button 
                                            type="primary" 
                                            ghost
                                            block
                                            icon={<EditOutlined />}
                                            onClick={handleCopySuggestions}
                                            style={{ marginBottom: 16 }}
                                        >
                                            将编写提纲复制到编辑器
                                        </Button>
                                        <div style={{ background: '#f9f9f9', padding: 12, borderRadius: 4, border: '1px dashed #d9d9d9' }}>
                                            <div style={{ color: '#999', marginBottom: 8 }}>提纲预览：</div>
                                            <div style={{ whiteSpace: 'pre-wrap', fontSize: '12px' }}>
                                                {parsedSuggestions.template}
                                            </div>
                                        </div>
                                    </>
                                ) : (
                                    <Empty description="暂无建议，请先在“需求配置”中生成" image={Empty.PRESENTED_IMAGE_SIMPLE}>
                                        <Button type="dashed" onClick={() => setActiveTab('requirement')}>去配置</Button>
                                    </Empty>
                                )}
                            </TabPane>
                        </Tabs>
                    </Card>
                </Col>

                {/* Right Column: Editor (Sticky) */}
                <Col span={15}>
                    <Card 
                        title="文档编辑器" 
                        bordered={false}
                        extra={
                            <Space>
                                {!isReadOnly ? (
                                    <>
                                        <Button icon={<EditOutlined />} onClick={handlePolish} loading={loading}>AI 润色</Button>
                                        <Button type="primary" icon={<SaveOutlined />} onClick={handleSave}>保存存档</Button>
                                    </>
                                ) : (
                                    <Button icon={<EyeOutlined />} disabled>仅查看</Button>
                                )}
                            </Space>
                        }
                        style={{ 
                            position: 'sticky', 
                            top: 24, 
                            height: 'calc(100vh - 48px)', // Use almost full height
                            display: 'flex', 
                            flexDirection: 'column' 
                        }}
                        bodyStyle={{ 
                            flex: 1, 
                            display: 'flex', 
                            flexDirection: 'column', 
                            padding: 0 
                        }}
                    >
                        <TextArea 
                            value={content} 
                            onChange={(e) => setContent(e.target.value)} 
                            disabled={isReadOnly}
                            style={{ 
                                flex: 1, 
                                resize: 'none', 
                                fontSize: '16px', 
                                lineHeight: '1.8',
                                padding: '24px',
                                border: 'none',
                                boxShadow: 'none',
                                outline: 'none'
                            }}
                            placeholder="在此撰写或粘贴正文..." 
                        />
                    </Card>
                </Col>
            </Row>
        </div>
    );
};

export default CorrespondenceEditor;