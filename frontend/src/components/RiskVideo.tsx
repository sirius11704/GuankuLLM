import React, { useState, useEffect } from 'react';
import { Card, Button, Upload, Table, Tag, Space, List, Image, Typography, Row, Col, message, Statistic, Modal, Form, Input, Select, Alert, Tooltip } from 'antd';
import { UploadOutlined, VideoCameraOutlined, WarningOutlined, PlusOutlined, FundProjectionScreenOutlined, UnorderedListOutlined } from '@ant-design/icons';
import client from '../api/client';

const { Title, Text, Paragraph } = Typography;
const { Option } = Select;

const RiskVideo: React.FC = () => {
    const [analyses, setAnalyses] = useState<any[]>([]);
    const [loading, setLoading] = useState(false);
    const [selectedAnalysis, setSelectedAnalysis] = useState<any>(null);
    const [frames, setFrames] = useState<any[]>([]);
    
    // Risk Library State
    const [isRiskModalOpen, setIsRiskModalOpen] = useState(false);
    const [isLibraryViewOpen, setIsLibraryViewOpen] = useState(false);
    const [riskLibrary, setRiskLibrary] = useState<any[]>([]);
    const [form] = Form.useForm();

    useEffect(() => {
        fetchAnalyses();
        fetchRiskLibrary();
    }, []);

    const fetchAnalyses = async () => {
        setLoading(true);
        try {
            const res = await client.get('/video-risk/analyses');
            setAnalyses(res.data);
            // Automatically select the latest one if exists for demo purposes
            if (res.data.length > 0 && !selectedAnalysis) {
                const latest = res.data[0];
                setSelectedAnalysis(latest);
                fetchFrames(latest.id);
            }
        } catch (error) {
            message.error('Failed to load analyses');
        } finally {
            setLoading(false);
        }
    };

    const fetchRiskLibrary = async () => {
        try {
            const res = await client.get('/risks/library');
            setRiskLibrary(res.data);
        } catch (error) {
            console.error("Failed to load risk library");
        }
    };

    const fetchFrames = async (analysisId: number) => {
        try {
            const res = await client.get(`/video-risk/analyses/${analysisId}/frames`);
            setFrames(res.data);
        } catch (error) {
            message.error('Failed to load risk frames');
        }
    };

    const handleUpload = async (options: any) => {
        const { file, onSuccess, onError } = options;
        const formData = new FormData();
        formData.append('file', file);

        try {
            await client.post('/video-risk/upload', formData, {
                headers: { 'Content-Type': 'multipart/form-data' },
            });
            message.success('Video signal connected. Analysis started.');
            onSuccess("Ok");
            fetchAnalyses();
        } catch (error) {
            message.error('Connection failed.');
            onError({ error });
        }
    };

    const handleAddRisk = async (values: any) => {
        try {
            await client.post('/risks/library', { ...values, source: 'User' });
            message.success('Risk added to library');
            setIsRiskModalOpen(false);
            form.resetFields();
            fetchRiskLibrary();
        } catch (error) {
            message.error('Failed to add risk');
        }
    };

    const frameColumns = [
        {
            title: '截图',
            dataIndex: 'frame_path',
            key: 'frame_path',
            width: 120,
            render: (text: string) => (
                <Image
                    width={100}
                    src={`${client.defaults.baseURL?.replace('/api/v1', '')}/static/${text.replace('uploads\\', '').replace('uploads/', '')}`}
                />
            )
        },
        {
            title: '时间点',
            dataIndex: 'timestamp_seconds',
            key: 'timestamp',
            width: 100,
            render: (val: number) => `${val.toFixed(2)}s`
        },
        {
            title: '风险类型',
            dataIndex: 'risk_type',
            key: 'risk_type',
            width: 120,
            render: (text: string) => <Tag color="red">{text}</Tag>
        },
        {
            title: '风险等级',
            dataIndex: 'risk_level',
            key: 'risk_level',
            width: 100,
            render: (text: string) => {
                const color = text === 'High' ? 'red' : text === 'Medium' ? 'orange' : 'blue';
                return <Tag color={color}>{text || 'Medium'}</Tag>;
            }
        },
        {
            title: '问题描述',
            dataIndex: 'risk_description',
            key: 'description',
            ellipsis: {
                showTitle: false,
            },
            render: (description: string) => (
                <Tooltip placement="topLeft" title={description} overlayStyle={{ maxWidth: 400 }}>
                    {description}
                </Tooltip>
            ),
        },
        {
            title: '建议措施',
            dataIndex: 'suggestion',
            key: 'suggestion',
            ellipsis: {
                showTitle: false,
            },
            render: (suggestion: string) => (
                <Tooltip placement="topLeft" title={suggestion} overlayStyle={{ maxWidth: 400 }}>
                    {suggestion}
                </Tooltip>
            ),
        }
    ];

    const riskLibraryColumns = [
        { title: '风险描述', dataIndex: 'description', key: 'description' },
        { title: '类型', dataIndex: 'risk_type', key: 'risk_type', render: (t: string) => <Tag>{t}</Tag> },
        { title: '等级', dataIndex: 'level', key: 'level', render: (t: string) => <Tag color={t==='High'?'red':t==='Medium'?'orange':'blue'}>{t}</Tag> },
        { title: '来源', dataIndex: 'source', key: 'source', render: (t: string) => <Tag>{t}</Tag> },
    ];

    return (
        <div className="risk-video-container">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 24 }}>
                <Title level={2}><VideoCameraOutlined /> 风险识别系统（测试版）</Title>
                <Space>
                    <Button icon={<UnorderedListOutlined />} onClick={() => setIsLibraryViewOpen(true)}>查看风险库</Button>
                    <Button icon={<PlusOutlined />} onClick={() => setIsRiskModalOpen(true)}>录入风险库</Button>
                    <Upload customRequest={handleUpload} showUploadList={false}>
                        <Button icon={<FundProjectionScreenOutlined />} type="primary">接入视频信号源</Button>
                    </Upload>
                </Space>
            </div>

            <Row gutter={24} style={{ height: 'calc(100vh - 200px)' }}>
                {/* Left Side: Video Player */}
                <Col span={10} style={{ height: '100%' }}>
                    <Card title="监控视频画面" style={{ height: '100%', display: 'flex', flexDirection: 'column' }} styles={{ body: { flex: 1 } }}>
                        {selectedAnalysis ? (
                            <div style={{ background: '#000', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff' }}>
                                <video 
                                    controls 
                                    style={{ maxWidth: '100%', maxHeight: '100%' }}
                                    src={`${client.defaults.baseURL?.replace('/api/v1', '')}/static/${encodeURIComponent(selectedAnalysis.video_path.split(/[\\/]/).pop() || '')}`}
                                />
                            </div>
                        ) : (
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', background: '#f0f2f5', color: '#999' }}>
                                请先接入视频信号源
                            </div>
                        )}
                        {selectedAnalysis && (
                            <div style={{ marginTop: 16 }}>
                                <Text strong>当前信号源: </Text> {selectedAnalysis.video_filename} <br/>
                                <Text strong>状态: </Text> <Tag color={selectedAnalysis.status === 'Completed' ? 'success' : 'processing'}>{selectedAnalysis.status}</Tag>
                            </div>
                        )}
                    </Card>
                </Col>
                
                {/* Right Side: Analysis Report Table */}
                <Col span={14} style={{ height: '100%', overflowY: 'auto' }}>
                    <Card title="智能风险分析报告" style={{ height: '100%' }}>
                        {selectedAnalysis ? (
                            <>
                                {selectedAnalysis.status === 'Processing' && <Alert title="正在进行AI风险分析，请稍后刷新..." type="info" showIcon style={{ marginBottom: 16 }} />}
                                <Table 
                                    dataSource={frames} 
                                    columns={frameColumns} 
                                    rowKey="id"
                                    pagination={{ pageSize: 5 }}
                                    scroll={{ y: 500 }}
                                />
                            </>
                        ) : (
                            <div style={{ textAlign: 'center', padding: 50, color: '#999' }}>
                                等待视频信号接入...
                            </div>
                        )}
                    </Card>
                </Col>
            </Row>

            <Modal
                title="录入风险库"
                open={isRiskModalOpen}
                onCancel={() => setIsRiskModalOpen(false)}
                footer={null}
            >
                <Form form={form} onFinish={handleAddRisk} layout="vertical">
                    <Form.Item name="risk_type" label="风险类型" initialValue="Safety" rules={[{ required: true }]}>
                        <Select>
                            <Option value="Safety">安全隐患</Option>
                            <Option value="Quality">质量问题</Option>
                            <Option value="Schedule">进度风险</Option>
                        </Select>
                    </Form.Item>
                    <Form.Item name="level" label="风险等级" initialValue="High" rules={[{ required: true }]}>
                        <Select>
                            <Option value="High">高 (High)</Option>
                            <Option value="Medium">中 (Medium)</Option>
                            <Option value="Low">低 (Low)</Option>
                        </Select>
                    </Form.Item>
                    <Form.Item name="description" label="风险描述" rules={[{ required: true }]}>
                        <Input.TextArea rows={4} placeholder="例如：工人未佩戴安全帽进入施工区域" />
                    </Form.Item>
                    <Form.Item>
                        <Button type="primary" htmlType="submit" block>确认录入</Button>
                    </Form.Item>
                </Form>
            </Modal>

            <Modal
                title="风险库列表"
                open={isLibraryViewOpen}
                onCancel={() => setIsLibraryViewOpen(false)}
                footer={null}
                width={800}
            >
                <Table 
                    dataSource={riskLibrary} 
                    columns={riskLibraryColumns} 
                    rowKey="id"
                    pagination={{ pageSize: 10 }}
                />
            </Modal>
        </div>
    );
};

export default RiskVideo;
