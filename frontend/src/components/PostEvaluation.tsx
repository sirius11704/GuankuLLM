import React, { useState, useEffect } from 'react';
import { 
  Card, 
  Select, 
  Button, 
  Form, 
  InputNumber, 
  Row, 
  Col, 
  Statistic, 
  Table, 
  Tag, 
  Alert,
  message,
  Typography,
  Steps,
  Modal,
  Input,
  Space,
  Grid,
  List
} from 'antd';
import { 
  CheckCircleOutlined, 
  DollarOutlined,
  PlusOutlined,
  DeleteOutlined,
  SearchOutlined,
  DownloadOutlined,
  BarChartOutlined,
  WarningOutlined,
  FileTextOutlined,
  ArrowLeftOutlined
} from '@ant-design/icons';
import ReactMarkdown from 'react-markdown';
import ReactECharts from 'echarts-for-react';
import client from '../api/client';
import { useUser, UserRole } from '../context/UserContext';
import { Popconfirm } from 'antd';

const { Title, Text, Paragraph } = Typography;
const { Option } = Select;
const { useBreakpoint } = Grid;

interface Project {
  id: number;
  name: string;
}

interface ContractItem {
    id: string;
    key_term: string;
    contract_requirement: string;
    execution_evidence: string;
    source: string;
}

interface CostItem {
    user_name: string;
    role: string;
    hours: number;
    coefficient: number;
    cost: number;
}

interface OtherCostItem {
    id: string;
    description: string;
    amount: number;
}

interface EconomicAnalysisData {
    contract_items: ContractItem[];
    cost_items: CostItem[];
    other_costs?: OtherCostItem[];
    total_cost: number;
    contract_amount: number;
    profit: number;
    cost_profit_ratio?: number;
    gross_margin?: number;
    industry_avg_cost_profit_ratio?: number;
    industry_avg_gross_margin?: number;
    system_avg_cost_profit_ratio?: number;
    system_avg_gross_margin?: number;
}

interface ComplianceItem {
    id: string;
    document_name: string;
    is_required: boolean;
    status: string;
    file_path?: string;
}

interface ComplianceCheckData {
    items: ComplianceItem[];
    score: number;
}

interface RiskAnalysisItem {
    id: number;
    risk_type: string;
    description: string;
    impact_analysis: string;
    goodwill_impact: string;
}

interface RiskAnalysisData {
    risks: RiskAnalysisItem[];
    goodwill_summary: string;
}

interface EvaluationResult {
  id: number;
  project_id: number;
  economic_score: number;
  execution_score: number;
  cost_analysis_json: string;
  compliance_analysis_json: string;
  risk_analysis_json: string;
  overview: string;
  project_experience: string;
  created_at: string;
}

const PostEvaluation: React.FC = () => {
  const { currentUserRole } = useUser();
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<number | undefined>(undefined);
  const [currentStep, setCurrentStep] = useState(0);
  const [loading, setLoading] = useState(false);
  
  // Step Data State
  const [econData, setEconData] = useState<EconomicAnalysisData | null>(null);
  const [compData, setCompData] = useState<ComplianceCheckData | null>(null);
  const [riskData, setRiskData] = useState<RiskAnalysisData | null>(null);
  
  // Final Result
  const [finalReport, setFinalReport] = useState<EvaluationResult | null>(null);
  
  // Manual Add Modal State
  const [isModalVisible, setIsModalVisible] = useState(false);
  const [newCostItem, setNewCostItem] = useState({
      user_name: '',
      role: 'Engineer',
      days: 0
  });
  
  // Other Cost Modal
  const [isOtherCostModalVisible, setIsOtherCostModalVisible] = useState(false);
  const [newOtherCost, setNewOtherCost] = useState({
      description: '',
      amount: 0
  });

  // Config State (Coefficients)
  const [config, setConfig] = useState({
    "Project Manager": 2.5,
    "Chief Engineer": 2.0,
    "Senior Engineer": 1.5,
    "Engineer": 1.0,
    "Other": 1.0
  });

  // Dashboard Chart State
  const [dashboardStats, setDashboardStats] = useState<{
      quadrant: any[];
      bar: any;
  } | null>(null);

  useEffect(() => {
    fetchProjects();
    fetchDashboardStats();
  }, []);

  const fetchDashboardStats = async () => {
      try {
          const res = await client.get('/evaluation/dashboard-stats');
          setDashboardStats(res.data);
      } catch (err) {
          console.error("Failed to load dashboard stats");
      }
  };

  const fetchProjects = async () => {
    try {
      const res = await client.get('/projects/');
      setProjects(res.data);
    } catch (err) {
      message.error('Failed to fetch projects');
    }
  };

  const handleProjectChange = async (value: number) => {
    setSelectedProjectId(value);
    setFinalReport(null); // Reset report when changing project
    setCurrentStep(0);
    
    // Check if report already exists
    try {
        const res = await client.get<EvaluationResult>(`/evaluation/${value}`);
        if (res.data) {
            setFinalReport(res.data);
            setCurrentStep(4); // Jump to report view
        }
    } catch (e) {
        // Not found, start new evaluation
        // No action needed, user will start from step 0
    }
  };

  const handleReEvaluate = () => {
    if (finalReport) {
        try {
            // Restore previous state from the report JSONs so user can edit them
            if (finalReport.cost_analysis_json) {
                setEconData(JSON.parse(finalReport.cost_analysis_json));
            }
            if (finalReport.compliance_analysis_json) {
                setCompData(JSON.parse(finalReport.compliance_analysis_json));
            }
            if (finalReport.risk_analysis_json) {
                setRiskData(JSON.parse(finalReport.risk_analysis_json));
            }
        } catch (e) {
            console.error("Failed to parse previous report data", e);
            message.warning("部分历史数据解析失败，可能需要重新填写");
        }
    }
    setFinalReport(null);
    setCurrentStep(0);
    message.success("已进入重新评价流程，请检查并更新数据");
  };

  const handleExportWord = async () => {
    if (!selectedProjectId) return;
    try {
        const res = await client.get(`/evaluation/${selectedProjectId}/export-word`, {
            responseType: 'blob'
        });
        const url = window.URL.createObjectURL(new Blob([res.data]));
        const link = document.createElement('a');
        link.href = url;
        link.setAttribute('download', `项目后评价报告.docx`);
        document.body.appendChild(link);
        link.click();
        link.remove();
        message.success("导出成功");
    } catch (err) {
        message.error("导出失败");
    }
  };

  // --- Step 1: Economic ---
  const fetchEconomicData = async () => {
    if (!selectedProjectId) return;
    
    // If data exists (e.g. restored from history), use it instead of refetching
    if (econData) {
        setCurrentStep(1);
        return;
    }

    setLoading(true);
    try {
      const res = await client.get<EconomicAnalysisData>(`/evaluation/prepare/economic/${selectedProjectId}`);
      setEconData(res.data);
      setCurrentStep(1);
    } catch (err) {
      message.error("Failed to load economic data");
    } finally {
      setLoading(false);
    }
  };

  // --- Step 2: Compliance ---
  const fetchComplianceData = async () => {
    if (!selectedProjectId) return;
    
    if (compData) {
        setCurrentStep(2);
        return;
    }

    setLoading(true);
    try {
      const res = await client.get<ComplianceCheckData>(`/evaluation/prepare/compliance/${selectedProjectId}`);
      setCompData(res.data);
      setCurrentStep(2);
    } catch (err) {
      message.error("Failed to load compliance data");
    } finally {
        setLoading(false);
    }
  };

  const handleCheckCompliance = async () => {
    if (!selectedProjectId || !compData) return;
    setLoading(true);
    try {
        const res = await client.post<ComplianceCheckData>(`/evaluation/check-compliance/${selectedProjectId}`, compData.items);
        setCompData(res.data);
        message.success("Compliance Check Completed");
    } catch (err) {
        message.error("Failed to check compliance");
    } finally {
        setLoading(false);
    }
  };

  const handleAddComplianceItem = () => {
      if (!compData) return;
      const newItem: ComplianceItem = {
          id: Date.now().toString(),
          document_name: "新文档要求",
          is_required: true,
          status: "Missing"
      };
      setCompData({
          ...compData,
          items: [...compData.items, newItem]
      });
  };

  const handleDeleteComplianceItem = (id: string) => {
      if (!compData) return;
      setCompData({
          ...compData,
          items: compData.items.filter(i => i.id !== id)
      });
  };

  // --- Step 3: Risk ---
  const fetchRiskData = async () => {
    if (!selectedProjectId) return;
    
    if (riskData) {
        setCurrentStep(3);
        return;
    }

    setLoading(true);
    try {
      const res = await client.get<RiskAnalysisData>(`/evaluation/prepare/risk/${selectedProjectId}`);
      setRiskData(res.data);
      setCurrentStep(3);
    } catch (err) {
      message.error("Failed to load risk data");
    } finally {
        setLoading(false);
    }
  };

  // --- Step 4: Generate Report ---
  const generateReport = async () => {
    if (!selectedProjectId || !econData || !compData || !riskData) return;
    setLoading(true);
    try {
      const payload = {
          project_id: selectedProjectId,
          economic_data: econData,
          compliance_data: compData,
          risk_data: riskData,
          config: config
      };
      const res = await client.post<EvaluationResult>('/evaluation/generate', payload);
      setFinalReport(res.data);
      setCurrentStep(4);
      message.success("Report Generated Successfully");
    } catch (err) {
      message.error("Failed to generate report");
    } finally {
      setLoading(false);
    }
  };

  const handleAddOtherCost = () => {
      if (!econData) return;
      
      const newItem: OtherCostItem = {
          id: Date.now().toString(),
          description: newOtherCost.description,
          amount: Number(newOtherCost.amount)
      };
      
      const currentOthers = econData.other_costs || [];
      const newOthers = [...currentOthers, newItem];
      
      // Recalc total
      const laborCost = econData.cost_items.reduce((acc, item) => acc + item.cost, 0);
      const otherCostTotal = newOthers.reduce((acc, item) => acc + item.amount, 0);
      const newTotal = laborCost + otherCostTotal;
      const newProfit = econData.contract_amount - newTotal;
      
      setEconData({
          ...econData,
          other_costs: newOthers,
          total_cost: newTotal,
          profit: newProfit
      });
      setIsOtherCostModalVisible(false);
      setNewOtherCost({ description: '', amount: 0 });
  };

  const handleDeleteOtherCost = (id: string) => {
      if (!econData) return;
      
      const currentOthers = econData.other_costs || [];
      const newOthers = currentOthers.filter(i => i.id !== id);
      
      // Recalc total
      const laborCost = econData.cost_items.reduce((acc, item) => acc + item.cost, 0);
      const otherCostTotal = newOthers.reduce((acc, item) => acc + item.amount, 0);
      const newTotal = laborCost + otherCostTotal;
      const newProfit = econData.contract_amount - newTotal;
      
      setEconData({
          ...econData,
          other_costs: newOthers,
          total_cost: newTotal,
          profit: newProfit
      });
  };

  const handleAddCostItem = () => {
      if (!econData) return;
      
      const hours = newCostItem.days * 8;
      const coeff = config[newCostItem.role as keyof typeof config] || 1.0;
      // Assuming Base Rate is hidden/fixed at 200 per hour for now as per previous logic inference
      // Or better, derive it? In previous edit I saw "Number(newVal) * 200 * newItems[index].coefficient"
      const BASE_RATE = 200; 
      const cost = hours * BASE_RATE * coeff;
      
      const newItem: CostItem = {
          user_name: newCostItem.user_name || "新增人员",
          role: newCostItem.role,
          hours: hours,
          coefficient: coeff,
          cost: cost
      };
      
      const newItems = [...econData.cost_items, newItem];
      const newTotal = newItems.reduce((acc, item) => acc + item.cost, 0);
      const newProfit = econData.contract_amount - newTotal;
      
      setEconData({
          ...econData,
          cost_items: newItems,
          total_cost: newTotal,
          profit: newProfit
      });
      
      setIsModalVisible(false);
      setNewCostItem({ user_name: '', role: 'Engineer', days: 0 });
  };

  const handleDeleteCostItem = (index: number) => {
      if (!econData) return;
      const newItems = [...econData.cost_items];
      newItems.splice(index, 1);
      
      const newTotal = newItems.reduce((acc, item) => acc + item.cost, 0);
      const newProfit = econData.contract_amount - newTotal;
      
      setEconData({
          ...econData,
          cost_items: newItems,
          total_cost: newTotal,
          profit: newProfit
      });
  };

  const handleAddContractItem = () => {
      if (!econData) return;
      const newItem: ContractItem = {
          id: Date.now().toString(),
          key_term: "新条款",
          contract_requirement: "请输入要求",
          execution_evidence: "请输入执行情况",
          source: "Manual"
      };
      setEconData({
          ...econData,
          contract_items: [...econData.contract_items, newItem]
      });
  };

  const handleDeleteContractItem = (id: string) => {
      if (!econData) return;
      setEconData({
          ...econData,
          contract_items: econData.contract_items.filter(i => i.id !== id)
      });
  };

    // Chart Data Preparation
    const getCostPieOption = () => {
        if (!econData) return {};
        const laborCost = econData.cost_items.reduce((acc, item) => acc + item.cost, 0);
        const otherCost = (econData.other_costs || []).reduce((acc, item) => acc + item.amount, 0);
        
        return {
            title: { text: '项目成本构成', left: 'center' },
            tooltip: { trigger: 'item' },
            legend: { orient: 'vertical', left: 'left' },
            series: [
                {
                    name: '成本',
                    type: 'pie',
                    radius: '50%',
                    data: [
                        { value: laborCost, name: '人工成本' },
                        { value: otherCost, name: '市场/其他成本' }
                    ],
                    emphasis: {
                        itemStyle: {
                            shadowBlur: 10,
                            shadowOffsetX: 0,
                            shadowColor: 'rgba(0, 0, 0, 0.5)'
                        }
                    }
                }
            ]
        };
    };

    const renderStepContent = () => {
      if (!selectedProjectId) return <Alert message="请先选择项目" type="info" />;
      
      switch (currentStep) {
          case 0: // Intro & Config
              return (
                <Card title="第一步：初始化参数与工时系数" bordered={false}>
                    <Paragraph>在开始评价前，请确认不同岗位的工时成本系数。系统将基于此计算人工成本。</Paragraph>
                    <Row gutter={[12, 12]}>
                    {Object.entries(config).map(([role, val]) => (
                        <Col key={role} xs={24} sm={12} md={8} lg={4}>
                        <Form.Item label={role}>
                            <InputNumber 
                            min={0.5} max={10} step={0.1} 
                            value={val} 
                            onChange={(v) => setConfig({...config, [role]: Number(v)})} 
                            style={{ width: '100%' }}
                            />
                        </Form.Item>
                        </Col>
                    ))}
                    </Row>
                    <div style={{ marginTop: 20 }}>
                        <Button block={isMobile} type="primary" onClick={fetchEconomicData} loading={loading}>
                            下一步：获取经济效益详情
                        </Button>
                    </div>
                </Card>
              );
          case 1: // Economic
              return (
                  <Card title="第二步：经济效益详情确认" bordered={false}>
                      <Row gutter={[12, 12]} style={{ marginBottom: 24, background: '#f5f5f5', padding: 16, borderRadius: 8 }}>
                        <Col xs={12} md={5}><Statistic title="合同金额" value={econData?.contract_amount} precision={2} suffix="元" /></Col>
                        <Col xs={12} md={5}><Statistic title="实际成本" value={econData?.total_cost} precision={2} suffix="元" valueStyle={{ color: '#cf1322' }} /></Col>
                        <Col xs={12} md={5}><Statistic title="利润" value={econData?.profit} precision={2} suffix="元" valueStyle={{ color: (econData?.profit || 0) >= 0 ? '#3f8600' : '#cf1322' }} /></Col>
                        <Col xs={12} md={4}>
                            <Statistic 
                                title="成本利润率" 
                                value={econData?.cost_profit_ratio} 
                                precision={2} 
                                suffix="%" 
                                valueStyle={{ color: '#1890ff' }} 
                            />
                            <div style={{ fontSize: 12, color: '#999' }}>行业平均: {econData?.industry_avg_cost_profit_ratio}%</div>
                        </Col>
                        <Col xs={24} md={5}>
                            <Statistic 
                                title="毛利率" 
                                value={econData?.gross_margin} 
                                precision={2} 
                                suffix="%" 
                                valueStyle={{ color: '#1890ff' }} 
                            />
                            <div style={{ fontSize: 12, color: '#999' }}>系统平均: {econData?.system_avg_gross_margin?.toFixed(2)}%</div>
                        </Col>
                      </Row>

                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <Title level={4}>1. 合同关键项执行情况 (可编辑)</Title>
                        <Button type="dashed" icon={<PlusOutlined />} onClick={handleAddContractItem}>添加关键项</Button>
                      </div>
                      <Table 
                        dataSource={econData?.contract_items || []}
                        rowKey="id"
                        pagination={false}
                        columns={[
                            { 
                                title: '合同条款/关键项', 
                                dataIndex: 'key_term', 
                                width: '20%',
                                render: (text: string, record: ContractItem, index: number) => (
                                    <Input 
                                        value={text} 
                                        onChange={(e) => {
                                            if (econData) {
                                                const newItems = [...econData.contract_items];
                                                newItems[index] = { ...newItems[index], key_term: e.target.value, source: 'User Edited' };
                                                setEconData({ ...econData, contract_items: newItems });
                                            }
                                        }}
                                    />
                                )
                            },
                            { 
                                title: '合同要求', 
                                dataIndex: 'contract_requirement', 
                                width: '30%',
                                render: (text: string, record: ContractItem, index: number) => (
                                    <Input.TextArea 
                                        value={text} 
                                        autoSize
                                        onChange={(e) => {
                                            if (econData) {
                                                const newItems = [...econData.contract_items];
                                                newItems[index] = { ...newItems[index], contract_requirement: e.target.value, source: 'User Edited' };
                                                setEconData({ ...econData, contract_items: newItems });
                                            }
                                        }}
                                    />
                                )
                            },
                            { 
                                title: '执行证据 (来自日志/月报)', 
                                dataIndex: 'execution_evidence', 
                                width: '30%',
                                render: (text: string, record: ContractItem, index: number) => (
                                    <Input.TextArea 
                                        value={text} 
                                        autoSize
                                        onChange={(e) => {
                                            if (econData) {
                                                const newItems = [...econData.contract_items];
                                                newItems[index] = { ...newItems[index], execution_evidence: e.target.value, source: 'User Edited' };
                                                setEconData({ ...econData, contract_items: newItems });
                                            }
                                        }}
                                    />
                                )
                            },
                            { title: '来源', dataIndex: 'source', width: '10%' },
                            {
                                title: '操作',
                                key: 'action',
                                width: '10%',
                                render: (_, record) => (
                                    <Button type="text" danger icon={<DeleteOutlined />} onClick={() => handleDeleteContractItem(record.id)} />
                                )
                            }
                        ]}
                      />
                      
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 24 }}>
                        <Title level={4} style={{ marginTop: 0 }}>2. 工时与成本详情 (可调整工时)</Title>
                        <Button onClick={() => setIsModalVisible(true)} type="dashed" icon={<DollarOutlined />}>添加人员成本</Button>
                      </div>
                      <Table 
                        dataSource={econData?.cost_items || []}
                        rowKey="user_name"
                        pagination={false}
                        columns={[
                            { title: '人员', dataIndex: 'user_name' },
                            { title: '角色', dataIndex: 'role' },
                            { 
                                title: '投入工时 (h)', 
                                dataIndex: 'hours',
                                render: (val: number, _, index: number) => (
                                    <InputNumber 
                                        min={0} 
                                        value={val} 
                                        onChange={(newVal) => {
                                            if (newVal !== null && econData) {
                                                const newItems = [...econData.cost_items];
                                                newItems[index] = { ...newItems[index], hours: Number(newVal), cost: Number(newVal) * 200 * newItems[index].coefficient }; // Assuming base rate 200, need to keep consistent with backend or just recalc simply
                                                // Actually backend uses BASE_RATE = 200. Let's assume 200 for now or fetch it? 
                                                // Better: Recalculate total cost too.
                                                const newTotal = newItems.reduce((acc, item) => acc + item.cost, 0);
                                                const newProfit = econData.contract_amount - newTotal;
                                                setEconData({
                                                    ...econData,
                                                    cost_items: newItems,
                                                    total_cost: newTotal,
                                                    profit: newProfit
                                                });
                                            }
                                        }} 
                                    />
                                )
                            },
                            { title: '系数', dataIndex: 'coefficient' },
                            { title: '折算成本 (元)', dataIndex: 'cost', render: (val: number) => val.toFixed(2) },
                            {
                                title: '操作',
                                key: 'action',
                                width: '10%',
                                render: (_, __, index) => (
                                    <Button type="text" danger icon={<DeleteOutlined />} onClick={() => handleDeleteCostItem(index)} />
                                )
                            }
                        ]}
                      />
                      
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 24 }}>
                        <Title level={4} style={{ marginTop: 0 }}>3. 市场开发及其他成本</Title>
                        <Button onClick={() => setIsOtherCostModalVisible(true)} type="dashed" icon={<PlusOutlined />}>添加其他成本</Button>
                      </div>
                      <Table 
                        dataSource={econData?.other_costs || []}
                        rowKey="id"
                        pagination={false}
                        summary={() => (
                            <Table.Summary.Row style={{ background: '#fafafa' }}>
                                <Table.Summary.Cell index={0}><Text strong>项目总成本</Text></Table.Summary.Cell>
                                <Table.Summary.Cell index={1}>
                                    <Text strong style={{ color: '#cf1322', fontSize: 16 }}>{econData?.total_cost.toFixed(2)} 元</Text>
                                </Table.Summary.Cell>
                                <Table.Summary.Cell index={2} />
                            </Table.Summary.Row>
                        )}
                        columns={[
                            { title: '成本描述', dataIndex: 'description' },
                            { title: '金额 (元)', dataIndex: 'amount', render: (val: number) => val.toFixed(2) },
                            {
                                title: '操作',
                                key: 'action',
                                width: '10%',
                                render: (_, record) => (
                                    <Button type="text" danger icon={<DeleteOutlined />} onClick={() => handleDeleteOtherCost(record.id)} />
                                )
                            }
                        ]}
                      />
                      
                      <div style={{ marginTop: 24, textAlign: 'right' }}>
                          <Space direction={isMobile ? 'vertical' : 'horizontal'} style={{ width: isMobile ? '100%' : undefined }}>
                            <Button block={isMobile} onClick={() => setCurrentStep(0)}>上一步</Button>
                            <Button block={isMobile} type="primary" onClick={fetchComplianceData} loading={loading}>
                                下一步：执行合规检查
                            </Button>
                          </Space>
                      </div>
                      
                      <div style={{ marginTop: 32 }}>
                        <ReactECharts option={getCostPieOption()} style={{ height: isMobile ? 260 : 300 }} />
                      </div>
                  </Card>
              );
          case 2: // Compliance
              return (
                  <Card title="第三步：执行合规性检查" bordered={false}>
                      <Alert message={`当前合规得分: ${compData?.score.toFixed(1)}`} type={compData?.score === 100 ? "success" : "warning"} showIcon style={{ marginBottom: 16 }} />
                      
                      <div style={{ display: 'flex', flexDirection: isMobile ? 'column' : 'row', justifyContent: 'space-between', alignItems: isMobile ? 'stretch' : 'center', marginBottom: 16, gap: 12 }}>
                        <Space direction={isMobile ? 'vertical' : 'horizontal'} style={{ width: isMobile ? '100%' : undefined }}>
                            <Button block={isMobile} type="primary" icon={<SearchOutlined />} onClick={handleCheckCompliance} loading={loading}>开始合规检查</Button>
                            <span style={{ color: '#999', fontSize: 12 }}>请先完善左侧"应归档文件"列表，再点击检查</span>
                        </Space>
                        <Button block={isMobile} type="dashed" icon={<PlusOutlined />} onClick={handleAddComplianceItem}>添加文档要求</Button>
                      </div>

                      <Table 
                        dataSource={compData?.items || []}
                        rowKey="id"
                        pagination={false}
                        columns={[
                            { 
                                title: '应归档文件', 
                                dataIndex: 'document_name',
                                render: (text: string, _, index: number) => (
                                    <Input 
                                        value={text}
                                        onChange={(e) => {
                                            if (compData) {
                                                const newItems = [...compData.items];
                                                newItems[index] = { ...newItems[index], document_name: e.target.value, status: 'Unknown' }; // Reset status on edit
                                                setCompData({ ...compData, items: newItems });
                                            }
                                        }}
                                    />
                                )
                            },
                            { 
                                title: '必要性', 
                                dataIndex: 'is_required', 
                                render: (v: boolean, _, index: number) => (
                                    <Select 
                                        value={v ? '必须' : '可选'} 
                                        onChange={(val) => {
                                            if (compData) {
                                                const newItems = [...compData.items];
                                                const isReq = val === '必须';
                                                newItems[index] = { ...newItems[index], is_required: isReq };
                                                setCompData({ ...compData, items: newItems });
                                            }
                                        }}
                                    >
                                        <Option value="必须">必须</Option>
                                        <Option value="可选">可选</Option>
                                    </Select>
                                )
                            },
                            { 
                                title: '状态', 
                                dataIndex: 'status', 
                                render: (v: string) => {
                                    let color = 'default';
                                    let text = '未检查';
                                    if (v === 'Found') { color = 'green'; text = '已归档'; }
                                    else if (v === 'Missing') { color = 'red'; text = '缺失'; }
                                    return <Tag color={color}>{text}</Tag>;
                                }
                            },
                            { title: '关联文件', dataIndex: 'file_path', render: (v: string) => v || '-' },
                            {
                                title: '操作',
                                key: 'action',
                                render: (_, record) => (
                                    <Button type="text" danger icon={<DeleteOutlined />} onClick={() => handleDeleteComplianceItem(record.id)} />
                                )
                            }
                        ]}
                      />
                      <div style={{ marginTop: 24, textAlign: 'right' }}>
                          <Space direction={isMobile ? 'vertical' : 'horizontal'} style={{ width: isMobile ? '100%' : undefined }}>
                            <Button block={isMobile} onClick={() => setCurrentStep(1)}>上一步</Button>
                            <Button block={isMobile} type="primary" onClick={fetchRiskData} loading={loading}>
                                下一步：商誉与风险分析
                            </Button>
                          </Space>
                      </div>
                  </Card>
              );
           case 3: // Risk
              return (
                  <Card title="第四步：商誉与合规性风险分析" bordered={false}>
                      <Alert message={riskData?.goodwill_summary} type="info" showIcon style={{ marginBottom: 16 }} />
                      <Table 
                        dataSource={riskData?.risks || []}
                        rowKey="id"
                        pagination={false}
                        scroll={{ x: 900 }}
                        columns={[
                            { title: '风险类型', dataIndex: 'risk_type', width: '15%' },
                            { title: '风险描述', dataIndex: 'description', width: '25%' },
                            { title: '影响分析', dataIndex: 'impact_analysis', width: '30%' },
                            { title: '商誉影响', dataIndex: 'goodwill_impact', width: '30%', render: (t: string) => <span style={{ color: t.includes('负面') ? 'red' : 'inherit' }}>{t}</span> },
                        ]}
                      />
                      <div style={{ marginTop: 24, textAlign: 'right' }}>
                          <Space direction={isMobile ? 'vertical' : 'horizontal'} style={{ width: isMobile ? '100%' : undefined }}>
                            <Button block={isMobile} onClick={() => setCurrentStep(2)}>上一步</Button>
                            <Button block={isMobile} type="primary" onClick={generateReport} loading={loading}>
                                生成综合评价报告
                            </Button>
                          </Space>
                      </div>
                  </Card>
              );
            case 4: // Report (Displayed below steps if finished, but logically it's the result)
                // If we are here, finalReport should be present
                return null; 
      }
  };

  const getQuadrantOption = () => {
      if (!dashboardStats) return {};
      return {
          title: { text: '项目评级四象限分布', left: 'center' },
          tooltip: {
              formatter: (params: any) => {
                  return `${params.data[2]}<br/>经济: ${params.data[0]}<br/>合规: ${params.data[1]}<br/>评级: ${params.data[3]}`;
              }
          },
          grid: { top: 50, bottom: 30, left: 40, right: 40 },
          xAxis: { name: '经济得分', min: 0, max: 100, splitLine: { show: true } },
          yAxis: { name: '合规得分', min: 0, max: 100, splitLine: { show: true } },
          series: [{
              type: 'scatter',
              data: dashboardStats.quadrant, // [econ, exec, name, category]
              symbolSize: 15,
              itemStyle: {
                  color: (params: any) => {
                      const cat = params.data[3];
                      if (cat.includes('明星')) return '#52c41a';
                      if (cat.includes('现金牛')) return '#faad14';
                      if (cat.includes('潜力')) return '#1890ff';
                      return '#ff4d4f';
                  }
              },
              markLine: {
                  silent: true,
                  data: [{ xAxis: 80 }, { yAxis: 80 }],
                  lineStyle: { type: 'dashed', color: '#999' }
              },
              markArea: {
                  silent: true,
                  itemStyle: { color: 'transparent', borderWidth: 0 },
                  label: { show: true, position: 'inside', color: '#999', fontSize: 14, fontWeight: 'bold' },
                  data: [
                      [{ name: '明星项目', xAxis: 80, yAxis: 80 }, { xAxis: 100, yAxis: 100 }],
                      [{ name: '现金牛项目', xAxis: 80, yAxis: 0 }, { xAxis: 100, yAxis: 80 }],
                      [{ name: '潜力项目', xAxis: 0, yAxis: 80 }, { xAxis: 80, yAxis: 100 }],
                      [{ name: '瘦狗项目', xAxis: 0, yAxis: 0 }, { xAxis: 80, yAxis: 80 }]
                  ]
              }
          }]
      };
  };

  const getBarOption = () => {
      if (!dashboardStats) return {};
      return {
          title: { 
              text: '各领域平均毛利率对比',
              subtext: '系统 vs 行业 vs 北京',
              left: 'center',
              top: 10
          },
          tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
          legend: { 
              data: ['系统平均', '全国行业平均', '北京市平均'], 
              top: 65, 
              left: 'center'
          },
          grid: { 
              left: '3%', 
              right: '4%', 
              bottom: '5%', 
              top: 110, 
              containLabel: true 
          },
          xAxis: { 
              type: 'category', 
              data: dashboardStats.bar.categories, 
              axisLabel: { 
                  interval: 0, 
                  rotate: 0, 
                  formatter: function (value: string) {
                      let res = "";
                      const maxLen = 4;
                      for(let i = 0; i < value.length; i += maxLen) {
                          res += value.substring(i, i+maxLen) + "\n";
                      }
                      return res;
                  },
                  lineHeight: 16
              } 
          },
          yAxis: { type: 'value', name: '毛利率 (%)' },
          series: [
              { 
                  name: '系统平均', 
                  type: 'bar', 
                  data: dashboardStats.bar.system, 
                  label: { show: true, position: 'top' }, 
                  barMaxWidth: 40
              },
              { 
                  name: '全国行业平均', 
                  type: 'bar', 
                  data: dashboardStats.bar.national, 
                  label: { show: true, position: 'top' },
                  barMaxWidth: 40
              },
              { 
                  name: '北京市平均', 
                  type: 'bar', 
                  data: dashboardStats.bar.beijing, 
                  label: { show: true, position: 'top' },
                  barMaxWidth: 40
              }
          ]
      };
  };

  // Delete Handler
  const handleDeleteEvaluation = async (projectId: number) => {
      try {
          await client.delete(`/evaluation/${projectId}`);
          message.success('后评价报告已删除');
          fetchDashboardStats(); // Refresh stats
      } catch (err) {
          message.error('删除失败');
      }
  };

  return (
    <div style={{ padding: isMobile ? 12 : 24 }}>
      <Title level={isMobile ? 3 : 2}>项目后评价系统</Title>
      
      {/* Dashboard Charts */}
      {!selectedProjectId && dashboardStats && (
          <>
            <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
                <Col xs={24} md={12}>
                    <Card bordered={false}>
                        <ReactECharts option={getQuadrantOption()} style={{ height: isMobile ? 280 : 350 }} />
                    </Card>
                </Col>
                <Col xs={24} md={12}>
                    <Card bordered={false}>
                        <ReactECharts option={getBarOption()} style={{ height: isMobile ? 300 : 350 }} />
                    </Card>
                </Col>
            </Row>
            
            <Card title="已完成评价报告列表" style={{ marginBottom: 24 }}>
                {isMobile ? (
                  <List
                    dataSource={dashboardStats.quadrant}
                    pagination={{ pageSize: 5 }}
                    renderItem={(record: any) => (
                      <List.Item style={{ padding: 0, marginBottom: 12 }}>
                        <Card style={{ width: '100%' }} bodyStyle={{ padding: 14 }}>
                          <Space direction="vertical" size={10} style={{ width: '100%' }}>
                            <div style={{ fontWeight: 600 }}>{record[2]}</div>
                            <Space wrap>
                              <Tag color={record[3]?.includes('明星') ? 'green' : 'default'}>{record[3]}</Tag>
                              <Tag>经济 {record[0]}</Tag>
                              <Tag>合规 {record[1]}</Tag>
                            </Space>
                            <Space wrap>
                              <Button size="small" onClick={() => handleProjectChange(record[4])}>查看</Button>
                              {currentUserRole === UserRole.ADMIN && (
                                <>
                                  <Button size="small" href={`${client.defaults.baseURL}/evaluation/${record[4]}/export-word`} target="_blank">下载</Button>
                                  <Popconfirm title="确定删除该报告吗？" onConfirm={() => handleDeleteEvaluation(record[4])}>
                                    <Button size="small" danger>删除</Button>
                                  </Popconfirm>
                                </>
                              )}
                            </Space>
                          </Space>
                        </Card>
                      </List.Item>
                    )}
                  />
                ) : (
                  <Table 
                      dataSource={dashboardStats.quadrant}
                      rowKey={(r: any) => r[2]}
                      pagination={{ pageSize: 5 }}
                      columns={[
                          { title: '项目名称', dataIndex: 2 },
                          { title: '综合评级', dataIndex: 3, render: (t: string) => <Tag color={t.includes('明星') ? 'green' : 'default'}>{t}</Tag> },
                          { title: '经济得分', dataIndex: 0 },
                          { title: '合规得分', dataIndex: 1 },
                          {
                              title: '操作',
                              key: 'action',
                              render: (_, record: any) => (
                                  <Space>
                                      <Button type="link" onClick={() => handleProjectChange(record[4])}>查看</Button>
                                      {currentUserRole === UserRole.ADMIN && (
                                          <>
                                              <Button type="link" href={`${client.defaults.baseURL}/evaluation/${record[4]}/export-word`} target="_blank">下载</Button>
                                              <Popconfirm title="确定删除该报告吗？" onConfirm={() => handleDeleteEvaluation(record[4])}>
                                                  <Button type="link" danger>删除</Button>
                                              </Popconfirm>
                                          </>
                                      )}
                                  </Space>
                              )
                          }
                      ]}
                  />
                )}
            </Card>
          </>
      )}

      {!selectedProjectId && (
        <Card title="开始新评价" style={{ marginBottom: 24 }}>
            <Form.Item label="选择待评价项目" style={{ marginBottom: 0 }}>
                <Select 
                    style={{ width: '100%' }} 
                    placeholder="请选择项目"
                    onChange={handleProjectChange}
                    value={selectedProjectId}
                    size={isMobile ? 'large' : 'middle'}
                >
                    {projects.map(p => (
                    <Option key={p.id} value={p.id}>{p.name}</Option>
                    ))}
                </Select>
                </Form.Item>
        </Card>
      )}
      
      {selectedProjectId && (
          <>
            <div style={{ marginBottom: 16 }}>
                <Button block={isMobile} icon={<ArrowLeftOutlined />} onClick={() => {
                    setSelectedProjectId(undefined);
                    setFinalReport(null);
                    setCurrentStep(0);
                    fetchDashboardStats();
                }}>返回主页</Button>
            </div>
            
            <Steps 
                current={currentStep} 
                style={{ marginBottom: 24 }}
                direction={isMobile ? 'vertical' : 'horizontal'}
                size={isMobile ? 'small' : 'default'}
                items={[
                    { title: '初始参数', icon: <DollarOutlined /> },
                    { title: '经济测算', icon: <BarChartOutlined /> },
                    { title: '合规检查', icon: <CheckCircleOutlined /> },
                    { title: '风险分析', icon: <WarningOutlined /> },
                    { title: '评价报告', icon: <FileTextOutlined /> }
                ]}
            />
            
            {renderStepContent()}
            
            {/* Final Report Display */}
            {finalReport && (
                <div style={{ marginTop: 32 }}>
                    <Card title="项目后评价综合报告" extra={<Button block={isMobile} icon={<DownloadOutlined />} href={`${client.defaults.baseURL}/evaluation/${selectedProjectId}/export-word`} target="_blank">导出 Word</Button>}>
                        <div style={{ marginBottom: 24, padding: 16, background: '#f5f5f5', borderRadius: 8 }}>
                            <Row gutter={[16, 16]}>
                                <Col xs={24} md={8}>
                                    <Statistic title="经济效益得分" value={finalReport.economic_score} precision={1} prefix={<DollarOutlined />} valueStyle={{ color: '#3f8600' }} />
                                </Col>
                                <Col xs={24} md={8}>
                                    <Statistic title="执行合规得分" value={finalReport.execution_score} precision={1} prefix={<CheckCircleOutlined />} valueStyle={{ color: '#cf1322' }} />
                                </Col>
                                <Col xs={24} md={8}>
                                    <div style={{ fontSize: 14, color: '#8c8c8c', marginBottom: 4 }}>综合评级</div>
                                    <Tag color="blue" style={{ fontSize: 16, padding: '4px 12px', whiteSpace: 'normal' }}>
                                        {finalReport.economic_score >= 80 && finalReport.execution_score >= 80 ? "明星项目" :
                                         finalReport.economic_score >= 80 ? "现金牛/风险项目" :
                                         finalReport.execution_score >= 80 ? "潜力项目" : "瘦狗项目"}
                                    </Tag>
                                </Col>
                            </Row>
                        </div>
                        <div style={{ fontSize: isMobile ? 14 : 16, lineHeight: 1.8, wordBreak: 'break-word' }}>
                          <ReactMarkdown>{finalReport.project_experience}</ReactMarkdown>
                        </div>
                    </Card>
                </div>
            )}
          </>
      )}
      
      <Modal
          title="手动添加人员成本"
          open={isModalVisible}
          onOk={handleAddCostItem}
          onCancel={() => setIsModalVisible(false)}
          width={isMobile ? '96%' : 520}
      >
          <Form layout="vertical">
              <Form.Item label="人员名称">
                  <Input 
                    value={newCostItem.user_name} 
                    onChange={(e) => setNewCostItem({...newCostItem, user_name: e.target.value})} 
                    placeholder="请输入姓名"
                  />
              </Form.Item>
              <Form.Item label="担任角色">
                  <Select 
                    value={newCostItem.role} 
                    onChange={(v) => setNewCostItem({...newCostItem, role: v})}
                  >
                      {Object.keys(config).map(role => (
                          <Option key={role} value={role}>{role}</Option>
                      ))}
                  </Select>
              </Form.Item>
              <Form.Item label="服务天数 (系统自动折算为8小时/天)">
                  <InputNumber 
                    min={0} 
                    value={newCostItem.days} 
                    onChange={(v) => setNewCostItem({...newCostItem, days: Number(v)})} 
                    style={{ width: '100%' }}
                  />
              </Form.Item>
          </Form>
      </Modal>
        <Modal
            title="添加其他成本"
            open={isOtherCostModalVisible}
            onOk={handleAddOtherCost}
            onCancel={() => setIsOtherCostModalVisible(false)}
            width={isMobile ? '96%' : 520}
        >
            <Form layout="vertical">
                <Form.Item label="成本描述">
                    <Input 
                        value={newOtherCost.description} 
                        onChange={e => setNewOtherCost({...newOtherCost, description: e.target.value})} 
                        placeholder="例如：差旅费、招待费"
                    />
                </Form.Item>
                <Form.Item label="金额 (元)">
                    <InputNumber 
                        style={{ width: '100%' }} 
                        value={newOtherCost.amount} 
                        onChange={v => setNewOtherCost({...newOtherCost, amount: Number(v)})} 
                    />
                </Form.Item>
            </Form>
        </Modal>
    </div>
  );
};

export default PostEvaluation;
