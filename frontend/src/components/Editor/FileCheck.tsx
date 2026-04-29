import React, { useState, useEffect } from 'react';
import { Card, Select, Upload, Button, Tabs, message, List, Tag, Typography, Spin, Row, Col, Input, Alert, Divider, Space } from 'antd';
import { UploadOutlined, RocketOutlined, CopyOutlined, DownloadOutlined, ArrowLeftOutlined } from '@ant-design/icons';
import client from '../../api/client';

const { Option } = Select;
const { Text, Paragraph } = Typography;
const { TextArea } = Input;

interface FileCheckProps {
    onBack: () => void;
}

const FileCheck: React.FC<FileCheckProps> = ({ onBack }) => {
    const [projects, setProjects] = useState<any[]>([]);
    const [selectedProject, setSelectedProject] = useState<number | null>(null);
    const [activeTab, setActiveTab] = useState('check');
    
    // Check State
    const [checkFile, setCheckFile] = useState<any>(null);
    const [checking, setChecking] = useState(false);
    const [checkResult, setCheckResult] = useState<any>(null);
    const [fixing, setFixing] = useState(false);
    const [fixedContent, setFixedContent] = useState<string>("");
    
    // Rewrite State
    const [sourceFile, setSourceFile] = useState<any>(null);
    const [targetFile, setTargetFile] = useState<any>(null);
    const [rewriting, setRewriting] = useState(false);
    const [rewrittenContent, setRewrittenContent] = useState<string>("");

    useEffect(() => {
        fetchProjects();
    }, []);

    const fetchProjects = async () => {
        try {
            const res = await client.get('/projects/'); // Assuming this endpoint exists and returns list
            // If not, use /dashboard/active-projects but user might want any project
            // Let's try /projects/ first, if error, fallback
            setProjects(res.data);
        } catch (err) {
             // Try active projects
             try {
                 const res2 = await client.get('/dashboard/active-projects');
                 setProjects(res2.data);
             } catch (e) {
                 message.error("无法加载项目列表");
             }
        }
    };

    const handleCheck = async () => {
        if (!selectedProject) return message.warning("请选择一个项目");
        if (!checkFile) return message.warning("请上传待检查文件");
        
        setChecking(true);
        setCheckResult(null);
        setFixedContent("");
        
        const formData = new FormData();
        formData.append('project_id', String(selectedProject));
        formData.append('file', checkFile);
        
        try {
            const res = await client.post('/editor/check-consistency', formData);
            setCheckResult(res.data);
            message.success("检查完成");
        } catch (err) {
            message.error("检查失败，请重试");
        } finally {
            setChecking(false);
        }
    };

    const handleFix = async () => {
        if (!checkResult || !checkResult.parsed_content) return;
        setFixing(true);
        try {
            const res = await client.post('/editor/fix-document', {
                project_id: selectedProject,
                content: checkResult.parsed_content,
                issues: checkResult.issues
            });
            setFixedContent(res.data.fixed_content);
            message.success("AI 修复完成");
        } catch (err) {
            message.error("修复失败");
        } finally {
            setFixing(false);
        }
    };
    
    const handleRewrite = async () => {
        if (!selectedProject) return message.warning("请选择一个项目");
        if (!sourceFile) return message.warning("请上传待改写文件");
        if (!targetFile) return message.warning("请上传目标格式文件");
        
        setRewriting(true);
        setRewrittenContent("");
        
        const formData = new FormData();
        formData.append('project_id', String(selectedProject));
        formData.append('source_file', sourceFile);
        formData.append('target_file', targetFile);
        
        try {
            const res = await client.post('/editor/rewrite-document', formData);
            setRewrittenContent(res.data.rewritten_content);
            message.success("改写完成");
        } catch (err) {
            message.error("改写失败");
        } finally {
            setRewriting(false);
        }
    };
    
    const handleDownload = (content: string, filename: string) => {
        const element = document.createElement("a");
        const file = new Blob([content], {type: 'application/msword'}); // Text/Word
        element.href = URL.createObjectURL(file);
        element.download = filename;
        document.body.appendChild(element);
        element.click();
        document.body.removeChild(element);
    };

    const handleCopy = (content: string) => {
        navigator.clipboard.writeText(content);
        message.success("已复制到剪贴板");
    };

    const renderCheckTab = () => (
        <div style={{ marginTop: 16 }}>
             <Row gutter={24}>
                <Col span={8}>
                    <Card title="1. 上传与配置" size="small">
                        <div style={{ marginBottom: 16 }}>
                            <Text strong>选择项目：</Text>
                            <Select 
                                style={{ width: '100%', marginTop: 8 }} 
                                placeholder="选择关联项目"
                                value={selectedProject}
                                onChange={setSelectedProject}
                            >
                                {projects.map(p => <Option key={p.id} value={p.id}>{p.name}</Option>)}
                            </Select>
                        </div>
                        <div style={{ marginBottom: 16 }}>
                            <Text strong>上传文件 (Word/PDF)：</Text>
                            <Upload 
                                beforeUpload={file => { setCheckFile(file); return false; }}
                                maxCount={1}
                                onRemove={() => setCheckFile(null)}
                            >
                                <Button icon={<UploadOutlined />} style={{ marginTop: 8, width: '100%' }}>点击上传</Button>
                            </Upload>
                        </div>
                        <Button type="primary" onClick={handleCheck} loading={checking} block icon={<RocketOutlined />}>
                            开始智能检查
                        </Button>
                    </Card>
                </Col>
                <Col span={16}>
                    <Card title="2. 检查结果" size="small" style={{ minHeight: 400 }}>
                        {checking ? <div style={{textAlign: 'center', padding: 50}}><Spin tip="正在分析文件内容与项目数据..." /></div> : 
                         !checkResult ? <div style={{textAlign: 'center', padding: 50, color: '#999'}}>请先进行检查</div> : (
                             <div>
                                 <Alert 
                                    message={`综合评分: ${checkResult.overall_score} 分`}
                                    description={checkResult.summary}
                                    type={checkResult.overall_score > 80 ? 'success' : 'warning'}
                                    showIcon
                                    style={{ marginBottom: 16 }}
                                 />
                                 <List
                                    header={<Text strong>发现的问题 ({checkResult.issues.length})</Text>}
                                    dataSource={checkResult.issues}
                                    renderItem={(item: any) => (
                                        <List.Item>
                                            <div style={{ width: '100%' }}>
                                                <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                                                    <Tag color={item.severity === 'High' ? 'red' : 'orange'}>{item.severity}</Tag>
                                                    <Tag color="blue">{item.issue_type}</Tag>
                                                </div>
                                                <Paragraph style={{ marginTop: 8, marginBottom: 4 }}>
                                                    <Text type="secondary">原文：</Text> <Text delete>{item.original_text}</Text>
                                                </Paragraph>
                                                <Paragraph style={{ marginBottom: 4 }}>
                                                    <Text type="success">建议：</Text> {item.suggestion}
                                                </Paragraph>
                                                <Text type="secondary" style={{ fontSize: 12 }}>{item.description}</Text>
                                            </div>
                                        </List.Item>
                                    )}
                                 />
                                 
                                 <Divider />
                                 
                                 {!fixedContent ? (
                                     <Button type="primary" onClick={handleFix} loading={fixing} icon={<RocketOutlined />}>
                                         AI 一键修复全部问题
                                     </Button>
                                 ) : (
                                     <div>
                                         <Alert message="修复已完成" type="success" showIcon style={{ marginBottom: 16 }} />
                                         <TextArea rows={10} value={fixedContent} onChange={e => setFixedContent(e.target.value)} />
                                         <Space style={{ marginTop: 16 }}>
                                             <Button icon={<CopyOutlined />} onClick={() => handleCopy(fixedContent)}>复制内容</Button>
                                             <Button icon={<DownloadOutlined />} onClick={() => handleDownload(fixedContent, 'fixed_document.doc')}>下载 Word</Button>
                                         </Space>
                                     </div>
                                 )}
                             </div>
                         )}
                    </Card>
                </Col>
             </Row>
        </div>
    );

    const renderRewriteTab = () => (
        <div style={{ marginTop: 16 }}>
            <Row gutter={24}>
                <Col span={8}>
                    <Card title="1. 配置与上传" size="small">
                         <div style={{ marginBottom: 16 }}>
                            <Text strong>选择项目：</Text>
                            <Select 
                                style={{ width: '100%', marginTop: 8 }} 
                                placeholder="选择关联项目"
                                value={selectedProject}
                                onChange={setSelectedProject}
                            >
                                {projects.map(p => <Option key={p.id} value={p.id}>{p.name}</Option>)}
                            </Select>
                        </div>
                        <div style={{ marginBottom: 16 }}>
                            <Text strong>上传待改写文件 (内容源)：</Text>
                            <Upload 
                                beforeUpload={file => { setSourceFile(file); return false; }}
                                maxCount={1}
                                onRemove={() => setSourceFile(null)}
                            >
                                <Button icon={<UploadOutlined />} style={{ marginTop: 8, width: '100%' }}>上传内容文件</Button>
                            </Upload>
                        </div>
                        <div style={{ marginBottom: 16 }}>
                            <Text strong>上传目标格式文件 (样式模版)：</Text>
                            <Upload 
                                beforeUpload={file => { setTargetFile(file); return false; }}
                                maxCount={1}
                                onRemove={() => setTargetFile(null)}
                            >
                                <Button icon={<UploadOutlined />} style={{ marginTop: 8, width: '100%' }}>上传格式文件</Button>
                            </Upload>
                        </div>
                        <Button type="primary" onClick={handleRewrite} loading={rewriting} block icon={<RocketOutlined />}>
                            开始智能改写
                        </Button>
                    </Card>
                </Col>
                <Col span={16}>
                    <Card title="2. 改写结果" size="small" style={{ minHeight: 400 }}>
                        {rewriting ? <div style={{textAlign: 'center', padding: 50}}><Spin tip="正在读取双文件并生成新内容..." /></div> :
                         !rewrittenContent ? <div style={{textAlign: 'center', padding: 50, color: '#999'}}>请上传文件并开始改写</div> : (
                             <div>
                                 <Alert title="改写成功" type="success" showIcon style={{ marginBottom: 16 }} />
                                 <TextArea rows={20} value={rewrittenContent} onChange={e => setRewrittenContent(e.target.value)} />
                                 <Space style={{ marginTop: 16 }}>
                                     <Button icon={<CopyOutlined />} onClick={() => handleCopy(rewrittenContent)}>复制内容</Button>
                                     <Button icon={<DownloadOutlined />} onClick={() => handleDownload(rewrittenContent, 'rewritten_document.doc')}>下载 Word</Button>
                                 </Space>
                             </div>
                         )}
                    </Card>
                </Col>
            </Row>
        </div>
    );

    return (
        <div style={{ padding: 24 }}>
            <Button icon={<ArrowLeftOutlined />} onClick={onBack} style={{ marginBottom: 16 }}>返回</Button>
            <Card>
                <Tabs
                    activeKey={activeTab}
                    onChange={setActiveTab}
                    items={[
                        { key: 'check', label: '智能文件检查', children: renderCheckTab() },
                        { key: 'rewrite', label: '智能文件改写', children: renderRewriteTab() }
                    ]}
                />
            </Card>
        </div>
    );
};

export default FileCheck;