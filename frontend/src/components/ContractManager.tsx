import React, { useState, useEffect } from 'react';
import { 
    Table, Button, Upload, message, Modal, Form, 
    Input, InputNumber, DatePicker, Select, Space, Tag, 
    Typography, Row, Col, Divider
} from 'antd';
import { 
    UploadOutlined, FileTextOutlined, EditOutlined, 
    DeleteOutlined, SyncOutlined, PlusOutlined,
    MinusCircleOutlined, LinkOutlined
} from '@ant-design/icons';
import client from '../api/client';
import dayjs from 'dayjs';
import ReactECharts from 'echarts-for-react';

const { Title, Text } = Typography;

interface PaymentNode {
    name: string;
    ratio: number;
    amount: number;
    condition: string;
    date: string;
    note?: string;
    status?: string; // 'Paid', 'Unpaid'
}

interface Contract {
    id: number;
    name: string;
    service_content: string;
    unit_name: string;
    amount: number;
    sign_date: string;
    management_type: string;
    contact_person: string;
    contact_info: string;
    paid_amount: number;
    unpaid_amount: number;
    file_path: string;
    payment_nodes: PaymentNode[];
}

interface ContractManagerProps {
    projectId: number;
    readOnly?: boolean;
}

const ContractManager: React.FC<ContractManagerProps> = ({ projectId, readOnly = false }) => {
    const [contracts, setContracts] = useState<Contract[]>([]);
    const [isModalVisible, setIsModalVisible] = useState(false);
    const [editingContract, setEditingContract] = useState<Contract | null>(null);
    const [networkVisible, setNetworkVisible] = useState(false);
    const [statusVisible, setStatusVisible] = useState(false);
    const [form] = Form.useForm();

    // Smart Match State
    const [matchModalVisible, setMatchModalVisible] = useState(false);
    const [matchCandidates, setMatchCandidates] = useState<any[]>([]);
    const [currentMatchFieldKey, setCurrentMatchFieldKey] = useState<number | null>(null);

    useEffect(() => {
        if (projectId) fetchContracts();
    }, [projectId]);

    const fetchContracts = async () => {
        try {
            const res = await client.get(`/contracts/${projectId}`);
            setContracts(res.data);
        } catch (err) {
            message.error("Failed to fetch contracts");
        }
    };

    const handleUpload = async (info: any) => {
        const formData = new FormData();
        formData.append('file', info.file);
        formData.append('project_id', projectId.toString());
        
        message.loading("Analyzing contract...", 0);
        try {
            await client.post('/contracts/upload', formData, {
                headers: { 'Content-Type': 'multipart/form-data' }
            });
            message.destroy();
            message.success("Contract uploaded and analyzed successfully");
            fetchContracts();
        } catch (err) {
            message.destroy();
            message.error("Failed to upload/analyze contract");
        }
    };

    const handleDelete = async (id: number) => {
        try {
            await client.delete(`/contracts/${id}`);
            message.success("Deleted successfully");
            fetchContracts();
        } catch (err) {
            message.error("Failed to delete");
        }
    };

    const handleSyncSchedule = async (id: number) => {
        try {
            await client.post(`/contracts/${id}/sync-schedule`);
            message.success("Payment nodes synced with schedule");
            fetchContracts();
        } catch (err) {
            message.error("Sync failed");
        }
    };
    
    const handleEdit = (record: Contract) => {
        setEditingContract(record);
        form.setFieldsValue({
            ...record,
            sign_date: record.sign_date ? dayjs(record.sign_date) : null
        });
        setIsModalVisible(true);
    };

    const handleSmartMatch = async (nodeName: string, fieldKey: number) => {
        if (!nodeName) {
            message.warning("Please enter a node name first");
            return;
        }
        
        const formData = new FormData();
        formData.append('node_name', nodeName);
        
        const loadingMsg = message.loading("正在利用AI分析项目进度计划，请稍候...", 0);
        
        try {
            const res = await client.post(`/contracts/match-schedule-nodes?project_id=${projectId}`, formData);
            loadingMsg();
            
            if (res.data && res.data.length > 0) {
                setMatchCandidates(res.data);
                setCurrentMatchFieldKey(fieldKey);
                setMatchModalVisible(true);
            } else {
                message.info("No matching schedule tasks found");
            }
        } catch (err) {
            message.error("Match failed");
        }
    };

    const confirmMatch = (task: any) => {
        if (currentMatchFieldKey === null) return;
        
        const nodes = form.getFieldValue('payment_nodes');
        const currentNode = nodes[currentMatchFieldKey];
        
        // Update date
        currentNode.date = task.date;
        currentNode.note = `Synced with: ${task.name}`;
        
        // Update amount if ratio exists
        const totalAmount = form.getFieldValue('amount');
        if (totalAmount && currentNode.ratio) {
            currentNode.amount = (totalAmount * currentNode.ratio) / 100;
        }
        
        // Force update form
        nodes[currentMatchFieldKey] = currentNode;
        form.setFieldsValue({ payment_nodes: nodes });
        
        setMatchModalVisible(false);
        setMatchCandidates([]);
        setCurrentMatchFieldKey(null);
        message.success("Node synced with schedule");
    };

    const handleRatioChange = (value: number, key: number) => {
        const totalAmount = form.getFieldValue('amount');
        if (totalAmount && value) {
             const nodes = form.getFieldValue('payment_nodes');
             nodes[key].amount = (totalAmount * value) / 100;
             form.setFieldsValue({ payment_nodes: nodes });
        }
    };

    const handleSave = async () => {
        try {
            const values = await form.validateFields();
            const payload = {
                ...values,
                sign_date: values.sign_date ? values.sign_date.format('YYYY-MM-DD') : null,
                project_id: projectId
            };
            
            if (editingContract) {
                await client.patch(`/contracts/${editingContract.id}`, payload);
                message.success("Contract updated successfully");
            } else {
                 await client.post('/contracts/', payload);
                 message.success("Contract added manually");
            }
            
            setIsModalVisible(false);
            fetchContracts();
            form.resetFields();
            setEditingContract(null);
        } catch (err) {
            message.error("Failed to save");
            console.error(err);
        }
    };

    const getPaymentStatusData = () => {
        const data: any[] = [];
        const today = dayjs();
        
        contracts.forEach(c => {
            (c.payment_nodes || []).forEach((n: any, idx: number) => {
                const nodeDate = n.date ? dayjs(n.date) : null;
                const isPaid = n.status === 'Paid';
                const isOverdue = !isPaid && nodeDate && nodeDate.isBefore(today);
                const isUpcoming = !isPaid && nodeDate && nodeDate.diff(today, 'day') <= 7 && nodeDate.diff(today, 'day') >= 0;
                
                data.push({
                    key: `${c.id}-${idx}`,
                    contract_name: c.name,
                    node_name: n.name,
                    amount: n.amount,
                    date: n.date,
                    status: n.status || 'Unpaid',
                    isOverdue,
                    isUpcoming,
                    contractId: c.id,
                    nodeIndex: idx
                });
            });
        });
        return data.sort((a, b) => (a.date && b.date) ? dayjs(a.date).valueOf() - dayjs(b.date).valueOf() : 0);
    };

    const handleUpdateStatus = async (contractId: number, nodeIndex: number, status: string) => {
        const contract = contracts.find(c => c.id === contractId);
        if (!contract || !contract.payment_nodes) return;
        
        const newNodes = [...contract.payment_nodes];
        newNodes[nodeIndex] = { ...newNodes[nodeIndex], status: status };
        
        try {
            await client.patch(`/contracts/${contractId}`, { payment_nodes: newNodes });
            message.success(`Status updated to ${status}`);
            fetchContracts();
        } catch (err) {
            message.error("Failed to update status");
        }
    };

    const handleMarkUnpaid = async (contractId: number, nodeIndex: number) => {
        const contract = contracts.find(c => c.id === contractId);
        if (!contract || !contract.payment_nodes) return;
        
        const newNodes = [...contract.payment_nodes];
        newNodes[nodeIndex] = { ...newNodes[nodeIndex], status: 'Unpaid' };
        
        try {
            await client.patch(`/contracts/${contractId}`, { payment_nodes: newNodes });
            message.success("Marked as Unpaid");
            fetchContracts();
        } catch (err) {
            message.error("Failed to update status");
        }
    };

    const renderNetworkChart = () => {
        const nodes = [{ name: 'Consulting Unit (Me)', category: 0, symbolSize: 50 }];
        const links: any[] = [];
        const categories = [{ name: 'Me' }, { name: 'Partner' }];
        
        contracts.forEach(c => {
            nodes.push({ name: c.unit_name, category: 1, symbolSize: 30 });
            let label = 'Manages';
            if (c.management_type === 'Assist Management') label = 'Assists';
            if (c.management_type === 'Supervised By') label = 'Supervised By';
            
            if (c.management_type === 'Supervised By') {
                 links.push({ source: c.unit_name, target: 'Consulting Unit (Me)', label: { show: true, formatter: label } });
            } else {
                 links.push({ source: 'Consulting Unit (Me)', target: c.unit_name, label: { show: true, formatter: label } });
            }
        });
        
        const option = {
            title: { text: 'Contract Management Network', top: 'bottom', left: 'right' },
            tooltip: {},
            legend: [{ data: categories.map(a => a.name) }],
            series: [{
                type: 'graph',
                layout: 'force',
                data: nodes,
                links: links,
                categories: categories,
                roam: true,
                label: { show: true, position: 'right' },
                force: { repulsion: 1000 },
                lineStyle: { curveness: 0.3 }
            }]
        };
        
        return <ReactECharts option={option} style={{ height: 600 }} />;
    };

    const columns = [
        { title: '合同名称', dataIndex: 'name', key: 'name' },
        { title: '单位名称', dataIndex: 'unit_name', key: 'unit_name' },
        { title: '金额 (元)', dataIndex: 'amount', key: 'amount', render: (val: number) => val.toLocaleString() },
        { 
            title: '已付 / 未付', 
            key: 'payment_status',
            render: (_: any, r: Contract) => {
                const paid = (r.payment_nodes || []).filter(n => n.status === 'Paid').reduce((sum, n) => sum + (n.amount || 0), 0);
                const total = r.amount || 0;
                return (
                    <span>
                        <Text type="success">{paid.toLocaleString()}</Text> / <Text type="danger">{(total - paid).toLocaleString()}</Text>
                    </span>
                );
            }
        },
        { title: '管理方式', dataIndex: 'management_type', key: 'management_type', render: (text: string) => <Tag color={text === 'Direct Management' ? 'blue' : 'orange'}>{text}</Tag> },
        { title: '签署日期', dataIndex: 'sign_date', key: 'sign_date' },
        { 
            title: '合同文本', 
            key: 'file', 
            render: (_: any, record: Contract) => (
                record.file_path ? 
                <Button type="link" icon={<FileTextOutlined />} onClick={() => window.open(client.defaults.baseURL + "/static/" + record.file_path.split('\\').pop(), '_blank')}>查看</Button> :
                !readOnly && <Upload showUploadList={false} beforeUpload={() => false} onChange={(info) => { /* Handle manual upload */ }}>
                    <Button type="link" icon={<UploadOutlined />}>上传</Button>
                </Upload>
            )
        },
        {
            title: '操作',
            key: 'action',
            render: (_: any, record: Contract) => !readOnly && (
                <Space>
                    <Button icon={<EditOutlined />} onClick={() => handleEdit(record)} />
                    <Button icon={<SyncOutlined />} onClick={() => handleSyncSchedule(record.id)} title="Sync Payment Nodes with Schedule" />
                    <Button danger icon={<DeleteOutlined />} onClick={() => handleDelete(record.id)} />
                </Space>
            )
        }
    ];

    const renderPaymentChart = (contract: Contract) => {
        if (!contract.payment_nodes || contract.payment_nodes.length === 0) return null;
        
        const today = dayjs();
        const data = contract.payment_nodes.map((n: any) => {
            let color = '#1890ff'; // Default Blue for Future
            const nodeDate = n.date ? dayjs(n.date) : null;
            const status = n.status || 'Unpaid';
            
            if (status === 'Paid') {
                color = '#52c41a'; // Green
            } else if (status === 'Invoiced') {
                color = '#13c2c2'; // Cyan
            } else if (status === 'Returned') {
                color = '#722ed1'; // Purple
            } else if (nodeDate) {
                if (nodeDate.isBefore(today)) {
                    color = '#f5222d'; // Red (Overdue)
                } else if (nodeDate.diff(today, 'day') <= 7 && nodeDate.diff(today, 'day') >= 0) {
                    color = '#faad14'; // Yellow (Upcoming)
                }
            }
            
            return {
                value: n.amount,
                itemStyle: { color: color }
            };
        });

        const option = {
            title: { text: '付款节点执行情况', left: 'center' },
            tooltip: { trigger: 'axis' },
            xAxis: { type: 'category', data: contract.payment_nodes.map((n: any) => n.name) },
            yAxis: { type: 'value' },
            series: [{
                data: data,
                type: 'bar'
            }]
        };
        
        return <ReactECharts option={option} style={{ height: 300, marginTop: 20 }} />;
    };

    return (
        <div style={{ padding: 24 }}>
            <div style={{ marginBottom: 16, display: 'flex', justifyContent: 'space-between' }}>
                <Title level={4}>合同管理</Title>
                {!readOnly && (
                    <Space>
                        <Button type="primary" icon={<PlusOutlined />} onClick={() => { setEditingContract(null); form.resetFields(); setIsModalVisible(true); }}>手动添加</Button>
                        <Upload showUploadList={false} customRequest={handleUpload}>
                            <Button icon={<UploadOutlined />}>上传并智能分析</Button>
                        </Upload>
                        <Button onClick={() => setNetworkVisible(true)}>合同网络图</Button>
                        <Button onClick={() => setStatusVisible(true)}>付款状态表</Button>
                    </Space>
                )}
            </div>
            
            <Table 
                columns={columns} 
                dataSource={contracts} 
                rowKey="id" 
                expandable={{
                    expandedRowRender: (record) => (
                        <div style={{ padding: 16, background: '#f9f9f9' }}>
                            <Row gutter={24}>
                                <Col span={8}>
                                    <Title level={5}>基本信息</Title>
                                    <p><strong>服务内容:</strong> {record.service_content}</p>
                                    <p><strong>联系人:</strong> {record.contact_person} ({record.contact_info})</p>
                                    <p><strong>合同金额:</strong> {record.amount?.toLocaleString()} 元</p>
                                    <p><strong>签署日期:</strong> {record.sign_date}</p>
                                </Col>
                                <Col span={16}>
                                    {renderPaymentChart(record)}
                                </Col>
                            </Row>
                        </div>
                    )
                }}
            />

            <Modal
                title="合同网络图"
                open={networkVisible}
                onCancel={() => setNetworkVisible(false)}
                footer={null}
                width={1000}
            >
                {renderNetworkChart()}
            </Modal>

            <Modal
                title="付款状态表"
                open={statusVisible}
                onCancel={() => setStatusVisible(false)}
                footer={null}
                width={1000}
            >
                <Table
                    dataSource={getPaymentStatusData()}
                    columns={[
                        { title: '合同名称', dataIndex: 'contract_name', key: 'contract_name' },
                        { title: '节点名称', dataIndex: 'node_name', key: 'node_name' },
                        { title: '金额', dataIndex: 'amount', key: 'amount' },
                        { title: '日期', dataIndex: 'date', key: 'date' },
                        { 
                            title: '状态', 
                            key: 'status',
                            render: (_: any, r: any) => {
                                if (r.status === 'Paid') return <Tag color="green">已付款</Tag>;
                                if (r.status === 'Invoiced') return <Tag color="cyan">已开票</Tag>;
                                if (r.status === 'Returned') return <Tag color="purple">已回款</Tag>;
                                if (r.isOverdue) return <Tag color="red">已超期</Tag>;
                                if (r.isUpcoming) return <Tag color="orange">即将付款</Tag>;
                                return <Tag>未付</Tag>;
                            }
                        },
                        {
                            title: '操作',
                            key: 'action',
                            render: (_: any, r: any) => (
                                <Select 
                                    defaultValue={r.status || 'Unpaid'} 
                                    style={{ width: 100 }} 
                                    onChange={(val) => handleUpdateStatus(r.contractId, r.nodeIndex, val)}
                                >
                                    <Select.Option value="Unpaid">未付</Select.Option>
                                    <Select.Option value="Invoiced">已开票</Select.Option>
                                    <Select.Option value="Paid">已付款</Select.Option>
                                    <Select.Option value="Returned">已回款</Select.Option>
                                </Select>
                            )
                        }
                    ]}
                    rowClassName={(record: any) => {
                        if (record.isOverdue) return 'bg-red-50';
                        if (record.isUpcoming) return 'bg-yellow-50';
                        return '';
                    }}
                    onRow={(record: any) => ({
                        style: {
                            background: record.isOverdue ? '#fff1f0' : record.isUpcoming ? '#fffbe6' : 'inherit'
                        }
                    })}
                />
            </Modal>

            <Modal
                title={editingContract ? "编辑合同" : "新增合同"}
                open={isModalVisible}
                onOk={handleSave}
                onCancel={() => setIsModalVisible(false)}
                width={800}
            >
                <Form form={form} layout="vertical">
                    <Row gutter={16}>
                        <Col span={12}>
                            <Form.Item name="name" label="合同名称" rules={[{ required: true }]}><Input /></Form.Item>
                        </Col>
                        <Col span={12}>
                            <Form.Item name="unit_name" label="单位名称" rules={[{ required: true }]}><Input /></Form.Item>
                        </Col>
                    </Row>
                    <Row gutter={16}>
                        <Col span={8}>
                            <Form.Item name="amount" label="合同金额"><InputNumber style={{ width: '100%' }} /></Form.Item>
                        </Col>
                        <Col span={8}>
                            <Form.Item name="sign_date" label="签署日期"><DatePicker style={{ width: '100%' }} /></Form.Item>
                        </Col>
                        <Col span={8}>
                            <Form.Item name="management_type" label="管理方式">
                                <Select>
                                    <Select.Option value="Direct Management">直接管理</Select.Option>
                                    <Select.Option value="Assist Management">协助管理</Select.Option>
                                    <Select.Option value="Supervised By">受监管</Select.Option>
                                </Select>
                            </Form.Item>
                        </Col>
                    </Row>
                    <Form.Item name="service_content" label="服务内容"><Input.TextArea rows={3} /></Form.Item>
                    <Row gutter={16}>
                         <Col span={12}>
                            <Form.Item name="contact_person" label="联系人"><Input /></Form.Item>
                        </Col>
                        <Col span={12}>
                            <Form.Item name="contact_info" label="联系方式"><Input /></Form.Item>
                        </Col>
                    </Row>
                    <Divider>付款节点</Divider>
                    <Form.List name="payment_nodes">
                        {(fields, { add, remove }) => (
                            <>
                                {fields.map(({ key, name, ...restField }) => (
                                    <Space key={key} style={{ display: 'flex', marginBottom: 8 }} align="baseline">
                                        <Form.Item
                                            {...restField}
                                            name={[name, 'name']}
                                            rules={[{ required: true, message: 'Missing name' }]}
                                        >
                                            <Input placeholder="节点名称" />
                                        </Form.Item>
                                        <Button 
                                            icon={<LinkOutlined />} 
                                            title="关联进度计划" 
                                            onClick={() => handleSmartMatch(form.getFieldValue(['payment_nodes', name, 'name']), name)} 
                                        />
                                        <Form.Item
                                            {...restField}
                                            name={[name, 'ratio']}
                                        >
                                            <InputNumber placeholder="比例%" onChange={(val) => handleRatioChange(val as number, name)} />
                                        </Form.Item>
                                        <Form.Item
                                            {...restField}
                                            name={[name, 'amount']}
                                        >
                                            <InputNumber placeholder="金额" />
                                        </Form.Item>
                                        <Form.Item
                                            {...restField}
                                            name={[name, 'condition']}
                                        >
                                            <Input placeholder="条件" />
                                        </Form.Item>
                                        <Form.Item
                                            {...restField}
                                            name={[name, 'date']}
                                            getValueProps={(value) => ({ value: value ? dayjs(value) : null })}
                                            normalize={(value) => value ? value.format('YYYY-MM-DD') : null}
                                        >
                                            <DatePicker style={{ width: '100%' }} />
                                        </Form.Item>
                                        <MinusCircleOutlined onClick={() => remove(name)} />
                                    </Space>
                                ))}
                                <Form.Item>
                                    <Button type="dashed" onClick={() => add()} block icon={<PlusOutlined />}>
                                        添加付款节点
                                    </Button>
                                </Form.Item>
                            </>
                        )}
                    </Form.List>
                </Form>
            </Modal>

            <Modal
                title="选择关联的进度节点"
                open={matchModalVisible}
                onCancel={() => setMatchModalVisible(false)}
                footer={null}
            >
                <Table
                    dataSource={matchCandidates}
                    rowKey="id"
                    columns={[
                        { title: '任务名称', dataIndex: 'name', key: 'name' },
                        { title: '完成日期', dataIndex: 'date', key: 'date' },
                        { title: '匹配度', dataIndex: 'similarity', key: 'similarity', render: (val) => `${(val * 100).toFixed(0)}%` },
                        {
                            title: '操作',
                            key: 'action',
                            render: (_, record) => <Button type="primary" size="small" onClick={() => confirmMatch(record)}>选择</Button>
                        }
                    ]}
                />
            </Modal>
        </div>
    );
};

export default ContractManager;
