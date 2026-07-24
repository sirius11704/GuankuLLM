import React, { useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Divider,
  Form,
  Input,
  InputNumber,
  Modal,
  Progress,
  Row,
  Segmented,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
  message,
  Grid,
  List,
} from 'antd';
import {
  AreaChartOutlined,
  ArrowDownOutlined,
  ArrowUpOutlined,
  DollarOutlined,
  FireOutlined,
  LineChartOutlined,
  ReloadOutlined,
  SettingOutlined,
  TeamOutlined,
  ThunderboltOutlined,
  UserAddOutlined,
  WalletOutlined,
} from '@ant-design/icons';
import ReactECharts from 'echarts-for-react';
import dayjs from 'dayjs';
import client from '../api/client';

const { Title, Paragraph, Text } = Typography;
const { TextArea } = Input;
const { useBreakpoint } = Grid;

interface UsageTrendItem {
  date: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
}

interface CostTrendItem {
  date: string;
  cost: number;
}

interface TransactionItem {
  id: number;
  user_id?: number;
  full_name?: string;
  role?: string;
  type: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  amount: number;
  description: string;
  created_at: string;
}

interface RechargeRecordItem {
  id: number;
  user_id: number;
  full_name: string;
  role: string;
  amount: number;
  total_tokens: number;
  description: string;
  created_at: string;
}

interface OverviewCard {
  title: string;
  value: string | number;
  suffix: string;
  highlight: string;
}

interface UserSummaryItem {
  user_id: number;
  username: string;
  full_name: string;
  role: string;
  is_active: boolean;
  current_balance: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_used_tokens: number;
  total_spent_amount: number;
  total_recharge_amount: number;
  total_recharged_tokens: number;
  total_adjusted_tokens: number;
  last_transaction_at: string | null;
}

interface TokenUsageSummary {
  user_id: number;
  full_name: string;
  role: string;
  is_admin: boolean;
  input_price_per_million: number;
  output_price_per_million: number;
  default_balance: number;
  current_balance: number | null;
  total_input_tokens: number;
  total_output_tokens: number;
  total_used_tokens: number;
  total_recharged_tokens: number;
  total_spent_amount: number;
  total_recharge_amount: number;
  available_recharge_options: number[];
  recent_transactions: TransactionItem[];
  usage_trend: UsageTrendItem[];
  cost_trend: CostTrendItem[];
  token_mix: { name: string; value: number }[];
  overview_cards: OverviewCard[];
  monthly_quota_progress: number;
  estimated_days_remaining: number | null;
  recharge_rules: {
    min_amount: number;
    preset_amounts: number[];
    exchange_rate_hint: string;
  };
}

interface AdminTokenDashboard {
  full_name: string;
  role: string;
  is_admin: boolean;
  input_price_per_million: number;
  output_price_per_million: number;
  system_total_input_tokens: number;
  system_total_output_tokens: number;
  system_total_used_tokens: number;
  system_total_spent_amount: number;
  system_total_recharge_amount: number;
  system_total_recharged_tokens: number;
  system_total_adjusted_tokens: number;
  managed_user_count: number;
  active_user_count: number;
  overview_cards: OverviewCard[];
  usage_trend: UsageTrendItem[];
  cost_trend: CostTrendItem[];
  token_mix: { name: string; value: number }[];
  user_summaries: UserSummaryItem[];
  recharge_records: RechargeRecordItem[];
  recent_transactions: TransactionItem[];
  available_recharge_options: number[];
  recharge_rules: {
    min_amount: number;
    preset_amounts: number[];
    exchange_rate_hint: string;
  };
  pricing: {
    input_price_per_million: number;
    output_price_per_million: number;
    exchange_rate_hint: string;
  };
  recommended_actions: string[];
}

const numberFormatter = new Intl.NumberFormat('zh-CN');
const moneyFormatter = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const cardStyle: React.CSSProperties = {
  borderRadius: 18,
  border: '1px solid #edf2ff',
  boxShadow: '0 10px 30px rgba(15, 98, 254, 0.06)',
};

const panelBackground = 'linear-gradient(180deg, #ffffff 0%, #f7faff 100%)';

const LegacyTokenUsagePage: React.FC = () => {
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const [summary, setSummary] = useState<TokenUsageSummary | null>(null);
  const [adminDashboard, setAdminDashboard] = useState<AdminTokenDashboard | null>(null);
  const [loading, setLoading] = useState(false);
  const [isRechargeModalOpen, setIsRechargeModalOpen] = useState(false);
  const [rechargeLoading, setRechargeLoading] = useState(false);
  const [selectedAmount, setSelectedAmount] = useState<number | 'custom'>(10);
  const [customAmount, setCustomAmount] = useState<number | null>(null);
  const [isAdjustModalOpen, setIsAdjustModalOpen] = useState(false);
  const [adjustLoading, setAdjustLoading] = useState(false);
  const [pricingLoading, setPricingLoading] = useState(false);
  const [hermesCoeff, setHermesCoeff] = useState<number>(1.2);
  const [coeffLoading, setCoeffLoading] = useState(false);
  const [adminTab, setAdminTab] = useState('users');
  const [rechargeForm] = Form.useForm();
  const [adjustForm] = Form.useForm();
  const [pricingForm] = Form.useForm();

  const fetchSummary = async () => {
    setLoading(true);
    try {
      const res = await client.get('/token-usage/me');
      setSummary(res.data);
      if (res.data?.is_admin) {
        const adminRes = await client.get('/token-usage/admin/dashboard');
        setAdminDashboard(adminRes.data);
        pricingForm.setFieldsValue({
          input_price_per_million: adminRes.data.input_price_per_million,
          output_price_per_million: adminRes.data.output_price_per_million,
        });
        try {
          const coeffRes = await client.get('/system/token/hermes-coefficient');
          setHermesCoeff(coeffRes.data.coefficient);
        } catch {}
      } else {
        setAdminDashboard(null);
      }
    } catch (error) {
      message.error('获取流量统计失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSummary();
  }, []);

  const rechargeAmount = useMemo(() => {
    if (selectedAmount === 'custom') {
      return customAmount ?? 0;
    }
    return selectedAmount;
  }, [selectedAmount, customAmount]);

  const currentInputPrice = adminDashboard?.input_price_per_million ?? summary?.input_price_per_million ?? 5;
  const currentOutputPrice = adminDashboard?.output_price_per_million ?? summary?.output_price_per_million ?? 15;

  const estimatedTokens = useMemo(() => {
    if (rechargeAmount <= 0) return 0;
    const weightedPrice = currentInputPrice + currentOutputPrice;
    return Math.floor((rechargeAmount / weightedPrice) * 1_000_000);
  }, [currentInputPrice, currentOutputPrice, rechargeAmount]);

  const usageSource = summary?.is_admin ? adminDashboard : summary;

  const usageOption = useMemo(() => ({
    color: ['#1677ff', '#722ed1'],
    tooltip: { trigger: 'axis' },
    legend: { data: ['输入 Token', '输出 Token'], top: 0 },
    grid: { left: 12, right: 12, top: 48, bottom: 10, containLabel: true },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: usageSource?.usage_trend.map(item => item.date) || [],
      axisLine: { lineStyle: { color: '#d9e2f2' } },
    },
    yAxis: {
      type: 'value',
      name: 'Token',
      splitLine: { lineStyle: { color: '#eef3fb' } },
    },
    series: [
      {
        name: '输入 Token',
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 8,
        data: usageSource?.usage_trend.map(item => item.input_tokens) || [],
        lineStyle: { width: 3 },
        areaStyle: { color: 'rgba(22, 119, 255, 0.12)' },
      },
      {
        name: '输出 Token',
        type: 'line',
        smooth: true,
        symbol: 'circle',
        symbolSize: 8,
        data: usageSource?.usage_trend.map(item => item.output_tokens) || [],
        lineStyle: { width: 3 },
        areaStyle: { color: 'rgba(114, 46, 209, 0.12)' },
      },
    ],
  }), [usageSource]);

  const costOption = useMemo(() => ({
    tooltip: { trigger: 'axis' },
    grid: { left: 10, right: 10, top: 24, bottom: 10, containLabel: true },
    xAxis: {
      type: 'category',
      data: usageSource?.cost_trend.map(item => item.date) || [],
      axisLine: { lineStyle: { color: '#d9e2f2' } },
    },
    yAxis: {
      type: 'value',
      name: '元',
      splitLine: { lineStyle: { color: '#eef3fb' } },
    },
    series: [
      {
        name: '消耗成本',
        type: 'bar',
        barWidth: 22,
        data: usageSource?.cost_trend.map(item => item.cost) || [],
        itemStyle: {
          color: '#13c2c2',
          borderRadius: [8, 8, 0, 0],
        },
      },
    ],
  }), [usageSource]);

  const mixOption = useMemo(() => ({
    tooltip: { trigger: 'item' },
    color: ['#1677ff', '#722ed1'],
    legend: { bottom: 0, icon: 'circle' },
    series: [
      {
        type: 'pie',
        radius: ['52%', '74%'],
        center: ['50%', '45%'],
        avoidLabelOverlap: true,
        itemStyle: { borderRadius: 10, borderColor: '#fff', borderWidth: 3 },
        label: { formatter: '{b}\n{d}%' },
        data: usageSource?.token_mix || [],
      },
    ],
  }), [usageSource]);

  const balancePercent = useMemo(() => {
    if (!summary || summary.is_admin || summary.current_balance === null) {
      return 100;
    }
    const base = summary.default_balance + summary.total_recharged_tokens;
    if (!base) {
      return 0;
    }
    return Math.min((summary.current_balance / base) * 100, 100);
  }, [summary]);

  const handleRecharge = async () => {
    if (!summary) return;
    if (rechargeAmount < summary.recharge_rules.min_amount) {
      message.warning(`最少充值 ${summary.recharge_rules.min_amount} 元`);
      return;
    }

    setRechargeLoading(true);
    try {
      const res = await client.post('/token-usage/recharge', { amount: rechargeAmount });
      setSummary(res.data.summary);
      message.success('模拟充值成功，Token 已自动到账');
      setIsRechargeModalOpen(false);
      setSelectedAmount(summary.available_recharge_options[0] || 10);
      setCustomAmount(null);
      rechargeForm.resetFields();
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '充值失败');
    } finally {
      setRechargeLoading(false);
    }
  };

  const handleAdjustUserTokens = async () => {
    try {
      const values = await adjustForm.validateFields();
      setAdjustLoading(true);
      const res = await client.post('/token-usage/admin/adjust', values);
      setAdminDashboard(res.data.dashboard);
      setIsAdjustModalOpen(false);
      adjustForm.resetFields();
      message.success('已为目标用户增加 Token');
    } catch (error: any) {
      if (error?.errorFields) {
        setAdjustLoading(false);
        return;
      }
      message.error(error?.response?.data?.detail || '用户 Token 调整失败');
    } finally {
      setAdjustLoading(false);
    }
  };

  const handleUpdateCoefficient = async () => {
    try {
      const v = parseFloat(prompt('Hermes Token 估算系数 (1.0~3.0):', String(hermesCoeff)) || String(hermesCoeff));
      if (isNaN(v) || v < 1.0 || v > 3.0) { message.warning('系数范围: 1.0 ~ 3.0'); return; }
      setCoeffLoading(true);
      const res = await client.put('/system/token/hermes-coefficient', null, { params: { coefficient: v } });
      setHermesCoeff(res.data.coefficient);
      message.success(res.data.message);
    } catch (e: any) { message.error(e.response?.data?.detail || '更新失败'); }
    finally { setCoeffLoading(false); }
  };

  const handleUpdatePricing = async () => {
    try {
      const values = await pricingForm.validateFields();
      setPricingLoading(true);
      const res = await client.put('/token-usage/admin/pricing', values);
      setAdminDashboard(res.data.dashboard);
      setSummary(prev => prev ? {
        ...prev,
        input_price_per_million: res.data.dashboard.input_price_per_million,
        output_price_per_million: res.data.dashboard.output_price_per_million,
      } : prev);
      pricingForm.setFieldsValue(values);
      message.success('系统 Token 单价已更新');
    } catch (error: any) {
      if (error?.errorFields) {
        setPricingLoading(false);
        return;
      }
      message.error(error?.response?.data?.detail || '计费价格更新失败');
    } finally {
      setPricingLoading(false);
    }
  };

  const transactionColumns = [
    {
      title: '时间',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (value: string) => dayjs(value).format('YYYY-MM-DD HH:mm:ss'),
    },
    ...(summary?.is_admin ? [{
      title: '用户',
      dataIndex: 'full_name',
      key: 'full_name',
      render: (value: string, record: TransactionItem) => (
        <Space direction="vertical" size={0}>
          <Text strong>{value || '--'}</Text>
          <Text type="secondary">{record.role || '--'}</Text>
        </Space>
      ),
    }] : []),
    {
      title: '类型',
      dataIndex: 'type',
      key: 'type',
      render: (value: string) => {
        const color = value === 'recharge' ? 'green' : value === 'usage' ? 'blue' : 'orange';
        const label = value === 'recharge' ? '充值' : value === 'usage' ? '消耗' : '调整';
        return <Tag color={color}>{label}</Tag>;
      },
    },
    {
      title: '输入 Token',
      dataIndex: 'input_tokens',
      key: 'input_tokens',
      render: (value: number) => (
        <Space size={4}>
          <ArrowDownOutlined style={{ color: '#1677ff' }} />
          <span>{numberFormatter.format(value || 0)}</span>
        </Space>
      ),
    },
    {
      title: '输出 Token',
      dataIndex: 'output_tokens',
      key: 'output_tokens',
      render: (value: number) => (
        <Space size={4}>
          <ArrowUpOutlined style={{ color: '#722ed1' }} />
          <span>{numberFormatter.format(value || 0)}</span>
        </Space>
      ),
    },
    {
      title: '总量 / 金额',
      key: 'total',
      render: (_: unknown, record: TransactionItem) => (
        <Space direction="vertical" size={0}>
          <Text strong>{numberFormatter.format(record.total_tokens)} Token</Text>
          <Text type="secondary">¥ {moneyFormatter.format(record.amount || 0)}</Text>
        </Space>
      ),
    },
    {
      title: '说明',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
    },
  ];

  const userColumns = [
    {
      title: '用户信息',
      key: 'user',
      render: (_: unknown, record: UserSummaryItem) => (
        <Space direction="vertical" size={0}>
          <Text strong>{record.full_name}</Text>
          <Text type="secondary">{record.username} / {record.role}</Text>
        </Space>
      ),
    },
    {
      title: '状态',
      dataIndex: 'is_active',
      key: 'is_active',
      render: (value: boolean) => <Tag color={value ? 'green' : 'default'}>{value ? '启用' : '停用'}</Tag>,
    },
    {
      title: '当前余额',
      dataIndex: 'current_balance',
      key: 'current_balance',
      render: (value: number) => `${numberFormatter.format(value)} Token`,
    },
    {
      title: '累计消耗',
      dataIndex: 'total_used_tokens',
      key: 'total_used_tokens',
      render: (value: number) => numberFormatter.format(value),
    },
    {
      title: '累计充值',
      dataIndex: 'total_recharge_amount',
      key: 'total_recharge_amount',
      render: (value: number) => `¥ ${moneyFormatter.format(value)}`,
    },
    {
      title: '手动补充',
      dataIndex: 'total_adjusted_tokens',
      key: 'total_adjusted_tokens',
      render: (value: number) => `${numberFormatter.format(value)} Token`,
    },
    {
      title: '最近流水',
      dataIndex: 'last_transaction_at',
      key: 'last_transaction_at',
      render: (value: string | null) => value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '--',
    },
  ];

  const rechargeColumns = [
    {
      title: '时间',
      dataIndex: 'created_at',
      key: 'created_at',
      render: (value: string) => dayjs(value).format('YYYY-MM-DD HH:mm:ss'),
    },
    {
      title: '用户',
      dataIndex: 'full_name',
      key: 'full_name',
      render: (value: string, record: RechargeRecordItem) => (
        <Space direction="vertical" size={0}>
          <Text strong>{value}</Text>
          <Text type="secondary">{record.role}</Text>
        </Space>
      ),
    },
    {
      title: '充值金额',
      dataIndex: 'amount',
      key: 'amount',
      render: (value: number) => `¥ ${moneyFormatter.format(value)}`,
    },
    {
      title: '到账 Token',
      dataIndex: 'total_tokens',
      key: 'total_tokens',
      render: (value: number) => `${numberFormatter.format(value)} Token`,
    },
    {
      title: '说明',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
    },
  ];

  const renderMobileUserList = () => (
    <List
      dataSource={adminDashboard?.user_summaries || []}
      locale={{ emptyText: '暂无用户数据' }}
      renderItem={(item) => (
        <Card key={item.user_id} size="small" style={{ marginBottom: 12, borderRadius: 12 }}>
          <Space direction="vertical" size={8} style={{ width: '100%' }}>
            <div>
              <Text strong>{item.full_name}</Text>
              <div><Text type="secondary">{item.username} / {item.role}</Text></div>
            </div>
            <Space wrap>
              <Tag color={item.is_active ? 'green' : 'default'}>{item.is_active ? '启用' : '停用'}</Tag>
              <Tag color="blue">余额 {numberFormatter.format(item.current_balance)} Token</Tag>
            </Space>
            <Text type="secondary">累计消耗：{numberFormatter.format(item.total_used_tokens)} Token</Text>
            <Text type="secondary">累计充值：¥ {moneyFormatter.format(item.total_recharge_amount)}</Text>
            <Text type="secondary">手动补充：{numberFormatter.format(item.total_adjusted_tokens)} Token</Text>
            <Text type="secondary">最近流水：{item.last_transaction_at ? dayjs(item.last_transaction_at).format('YYYY-MM-DD HH:mm') : '--'}</Text>
          </Space>
        </Card>
      )}
    />
  );

  const renderMobileRechargeList = () => (
    <List
      dataSource={adminDashboard?.recharge_records || []}
      locale={{ emptyText: '暂无充值记录' }}
      renderItem={(item) => (
        <Card key={item.id} size="small" style={{ marginBottom: 12, borderRadius: 12 }}>
          <Space direction="vertical" size={8} style={{ width: '100%' }}>
            <div>
              <Text strong>{item.full_name}</Text>
              <div><Text type="secondary">{item.role}</Text></div>
            </div>
            <Text type="secondary">时间：{dayjs(item.created_at).format('YYYY-MM-DD HH:mm:ss')}</Text>
            <Text>充值金额：¥ {moneyFormatter.format(item.amount)}</Text>
            <Text>到账 Token：{numberFormatter.format(item.total_tokens)} Token</Text>
            <Text type="secondary">说明：{item.description || '--'}</Text>
          </Space>
        </Card>
      )}
    />
  );

  const renderMobileTransactionList = (items: TransactionItem[] = []) => (
    <List
      dataSource={items}
      locale={{ emptyText: '暂无流水记录' }}
      renderItem={(item) => {
        const color = item.type === 'recharge' ? 'green' : item.type === 'usage' ? 'blue' : 'orange';
        const label = item.type === 'recharge' ? '充值' : item.type === 'usage' ? '消耗' : '调整';
        return (
          <Card key={item.id} size="small" style={{ marginBottom: 12, borderRadius: 12 }}>
            <Space direction="vertical" size={8} style={{ width: '100%' }}>
              <Space wrap>
                <Tag color={color}>{label}</Tag>
                {item.full_name && <Tag>{item.full_name}</Tag>}
                {item.role && <Tag color="purple">{item.role}</Tag>}
              </Space>
              <Text type="secondary">时间：{dayjs(item.created_at).format('YYYY-MM-DD HH:mm:ss')}</Text>
              <Text>输入：{numberFormatter.format(item.input_tokens || 0)}</Text>
              <Text>输出：{numberFormatter.format(item.output_tokens || 0)}</Text>
              <Text strong>总量：{numberFormatter.format(item.total_tokens)} Token</Text>
              <Text type="secondary">金额：¥ {moneyFormatter.format(item.amount || 0)}</Text>
              <Text type="secondary">说明：{item.description || '--'}</Text>
            </Space>
          </Card>
        );
      }}
    />
  );

  return (
    <div style={{ paddingBottom: 32 }}>
      <Card style={{ ...cardStyle, marginBottom: 20, overflow: 'hidden' }} bodyStyle={{ padding: 0 }}>
        <div
          style={{
            padding: isMobile ? '20px 16px' : '28px 32px',
            background: 'linear-gradient(135deg, #0f62fe 0%, #36cfc9 55%, #adc6ff 100%)',
            color: '#fff',
          }}
        >
          <Row gutter={[24, 24]} align="middle">
            <Col xs={24} xl={15}>
              <Space direction="vertical" size={12} style={{ width: '100%' }}>
                <Space size={12} align="center" wrap>
                  <div
                    style={{
                      width: 52,
                      height: 52,
                      borderRadius: 16,
                      background: 'rgba(255,255,255,0.18)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      backdropFilter: 'blur(8px)',
                      flexShrink: 0,
                    }}
                  >
                    <AreaChartOutlined style={{ fontSize: 24, color: '#fff' }} />
                  </div>
                  <div>
                    <Title level={3} style={{ color: '#fff', margin: 0 }}>
                      {summary?.is_admin ? '管理员流量统计中心' : '流量统计'}
                    </Title>
                    <Text style={{ color: 'rgba(255,255,255,0.88)' }}>
                      {summary?.is_admin
                        ? '统一查看系统总消耗、用户充值、手动补充与计费单价'
                        : '统一监控 AI Token 余额、消耗、成本与充值情况'}
                    </Text>
                  </div>
                </Space>

                {summary && (
                  <Space wrap>
                    <Tag color="blue-inverse">用户：{summary.full_name}</Tag>
                    <Tag color="purple-inverse">角色：{summary.role}</Tag>
                    <Tag color="cyan-inverse">输入单价 ¥{currentInputPrice}/百万</Tag>
                    <Tag color="gold-inverse">输出单价 ¥{currentOutputPrice}/百万</Tag>
                    {summary.is_admin && adminDashboard && (
                      <Tag color="green-inverse">管理用户数：{adminDashboard.managed_user_count}</Tag>
                    )}
                  </Space>
                )}
              </Space>
            </Col>
            <Col xs={24} xl={9}>
              <Card
                bordered={false}
                bodyStyle={{ padding: isMobile ? 16 : 24 }}
                style={{
                  borderRadius: 20,
                  background: 'rgba(255,255,255,0.16)',
                  boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.18)',
                }}
              >
                <Row gutter={[16, 16]}>
                  <Col span={24}>
                    <Statistic
                      title={<span style={{ color: 'rgba(255,255,255,0.78)' }}>{summary?.is_admin ? '系统累计消耗 Token' : '当前可用 Token'}</span>}
                      value={summary?.is_admin
                        ? numberFormatter.format(adminDashboard?.system_total_used_tokens || 0)
                        : numberFormatter.format(summary?.current_balance || 0)}
                      suffix="Token"
                      valueStyle={{ color: '#fff', fontSize: isMobile ? 24 : 30 }}
                      prefix={<ThunderboltOutlined style={{ color: '#fff' }} />}
                    />
                  </Col>
                  <Col span={12}>
                    <div style={{ color: 'rgba(255,255,255,0.8)' }}>{summary?.is_admin ? '系统累计成本' : '累计消耗'}</div>
                    <div style={{ color: '#fff', fontSize: 18, fontWeight: 700 }}>
                      {summary?.is_admin
                        ? `¥ ${moneyFormatter.format(adminDashboard?.system_total_spent_amount || 0)}`
                        : numberFormatter.format(summary?.total_used_tokens || 0)}
                    </div>
                  </Col>
                  <Col span={12}>
                    <div style={{ color: 'rgba(255,255,255,0.8)' }}>{summary?.is_admin ? '用户累计充值' : '累计充值'}</div>
                    <div style={{ color: '#fff', fontSize: 18, fontWeight: 700 }}>
                      ¥ {moneyFormatter.format(summary?.is_admin ? (adminDashboard?.system_total_recharge_amount || 0) : (summary?.total_recharge_amount || 0))}
                    </div>
                  </Col>
                </Row>
                <Divider style={{ borderColor: 'rgba(255,255,255,0.18)', margin: '18px 0' }} />
                <Space wrap direction={isMobile ? 'vertical' : 'horizontal'} style={{ width: '100%' }}>
                  <Button block={isMobile} icon={<ReloadOutlined />} onClick={fetchSummary} loading={loading}>
                    刷新
                  </Button>
                  {!summary?.is_admin && (
                    <Button block={isMobile} type="primary" ghost icon={<WalletOutlined />} onClick={() => setIsRechargeModalOpen(true)}>
                      立即充值
                    </Button>
                  )}
                  {summary?.is_admin && (
                    <Button block={isMobile} type="primary" ghost icon={<UserAddOutlined />} onClick={() => setIsAdjustModalOpen(true)}>
                      增加用户 Token
                    </Button>
                  )}
                </Space>
              </Card>
            </Col>
          </Row>
        </div>
      </Card>

      {summary?.is_admin ? (
        <Alert
          showIcon
          type="info"
          message="管理员账号无需监控自身 Token 余额"
          description="当前页面聚焦系统总用量、成员消耗、充值记录、人工补充与计费规则维护。"
          style={{ ...cardStyle, marginBottom: 20 }}
        />
      ) : (
        <Alert
          showIcon
          type="success"
          message="个人 Token 统计"
          description="可查看个人 AI Token 余额、消耗、成本和模拟充值情况。"
          style={{ ...cardStyle, marginBottom: 20 }}
        />
      )}

      <Row gutter={[16, 16]} style={{ marginBottom: 20 }}>
        {(summary?.is_admin ? adminDashboard?.overview_cards : summary?.overview_cards)?.map((item) => (
          <Col xs={24} sm={12} xl={6} key={item.title}>
            <Card style={{ ...cardStyle, background: panelBackground }} bodyStyle={{ padding: isMobile ? 18 : 22 }}>
              <Space direction="vertical" size={6} style={{ width: '100%' }}>
                <Text type="secondary">{item.title}</Text>
                <Text style={{ color: item.highlight, fontWeight: 700, fontSize: isMobile ? 24 : 28 }}>
                  {typeof item.value === 'number' ? numberFormatter.format(item.value) : item.value}
                  <span style={{ fontSize: 14, marginLeft: 6, color: '#8c8c8c' }}>{item.suffix}</span>
                </Text>
                <Progress
                  percent={summary?.is_admin
                    ? 100
                    : item.title === '当前剩余 Token'
                      ? Number(balancePercent.toFixed(1))
                      : Number(summary?.monthly_quota_progress || 0)}
                  strokeColor={item.highlight}
                  trailColor="#eef3fb"
                  showInfo={false}
                  size="small"
                />
              </Space>
            </Card>
          </Col>
        ))}
      </Row>

      <Row gutter={[16, 16]} style={{ marginBottom: 20 }}>
        <Col xs={24} xl={16}>
          <Card
            title={<Space wrap><LineChartOutlined /> {summary?.is_admin ? '系统用量趋势' : '使用趋势'}</Space>}
            extra={!isMobile ? <Tag color="blue">近期待调用趋势</Tag> : null}
            style={{ ...cardStyle, background: panelBackground }}
          >
            <ReactECharts option={usageOption} style={{ height: isMobile ? 260 : 340 }} showLoading={loading} />
          </Card>
        </Col>
        <Col xs={24} xl={8}>
          <Space direction="vertical" size={16} style={{ width: '100%' }}>
            <Card style={{ ...cardStyle, background: panelBackground }} bodyStyle={{ padding: isMobile ? 18 : 22 }}>
              <Space direction="vertical" size={16} style={{ width: '100%' }}>
                <Space wrap>
                  <FireOutlined style={{ color: '#1677ff' }} />
                  <Text strong>{summary?.is_admin ? '系统概览' : '额度总览'}</Text>
                </Space>
                {!summary?.is_admin ? (
                  <>
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                        <Text>当前余额占比</Text>
                        <Text strong>{`${balancePercent.toFixed(1)}%`}</Text>
                      </div>
                      <Progress
                        percent={Number(balancePercent.toFixed(1))}
                        status="active"
                        strokeColor={{ '0%': '#1677ff', '100%': '#36cfc9' }}
                        trailColor="#edf2ff"
                        showInfo={false}
                      />
                    </div>
                    <Descriptions column={1} size="small" labelStyle={{ color: '#8c8c8c', width: 100 }}>
                      <Descriptions.Item label="默认额度">
                        {summary ? numberFormatter.format(summary.default_balance) : '--'} Token
                      </Descriptions.Item>
                      <Descriptions.Item label="累计充值">
                        {summary ? numberFormatter.format(summary.total_recharged_tokens) : '--'} Token
                      </Descriptions.Item>
                      <Descriptions.Item label="预计可用">
                        {summary?.estimated_days_remaining ? `${summary.estimated_days_remaining} 天` : '暂无足够数据'}
                      </Descriptions.Item>
                    </Descriptions>
                  </>
                ) : (
                  <Descriptions column={1} size="small" labelStyle={{ color: '#8c8c8c', width: 110 }}>
                    <Descriptions.Item label="管理用户">
                      {adminDashboard?.managed_user_count || 0} 人
                    </Descriptions.Item>
                    <Descriptions.Item label="活跃用户">
                      {adminDashboard?.active_user_count || 0} 人
                    </Descriptions.Item>
                    <Descriptions.Item label="手动补充总量">
                      {numberFormatter.format(adminDashboard?.system_total_adjusted_tokens || 0)} Token
                    </Descriptions.Item>
                  </Descriptions>
                )}
              </Space>
            </Card>
            <Card title={<Space wrap><DollarOutlined /> 成本趋势</Space>} style={{ ...cardStyle, background: panelBackground }}>
              <ReactECharts option={costOption} style={{ height: isMobile ? 220 : 260 }} showLoading={loading} />
            </Card>
            <Card title={<Space wrap><AreaChartOutlined /> Token 构成</Space>} style={{ ...cardStyle, background: panelBackground }}>
              <ReactECharts option={mixOption} style={{ height: isMobile ? 220 : 280 }} showLoading={loading} />
            </Card>
          </Space>
        </Col>
      </Row>

      {!summary?.is_admin && summary && (
        <Row gutter={[16, 16]} style={{ marginBottom: 20 }}>
          <Col xs={24} xl={16}>
            <Card title="近期流水" style={{ ...cardStyle, background: panelBackground }}>
              {isMobile ? renderMobileTransactionList(summary.recent_transactions) : (
                <Table
                  rowKey="id"
                  columns={transactionColumns}
                  dataSource={summary.recent_transactions}
                  pagination={{ pageSize: 6 }}
                  scroll={{ x: 900 }}
                />
              )}
            </Card>
          </Col>
          <Col xs={24} xl={8}>
            <Card title="充值说明" style={{ ...cardStyle, background: panelBackground }}>
              <Space direction="vertical" size={14} style={{ width: '100%' }}>
                <Paragraph style={{ marginBottom: 0 }}>
                  支持按金额充值，系统将根据当前输入/输出 Token 单价自动折算到账额度。
                </Paragraph>
                <Descriptions column={1} size="small" labelStyle={{ width: 110 }}>
                  <Descriptions.Item label="最低充值">
                    ¥ {summary.recharge_rules.min_amount}
                  </Descriptions.Item>
                  <Descriptions.Item label="预设充值档位">
                    {summary.recharge_rules.preset_amounts.join(' / ')} 元
                  </Descriptions.Item>
                  <Descriptions.Item label="折算说明">
                    {summary.recharge_rules.exchange_rate_hint}
                  </Descriptions.Item>
                </Descriptions>
                <Button type="primary" icon={<WalletOutlined />} block onClick={() => setIsRechargeModalOpen(true)}>
                  模拟充值
                </Button>
              </Space>
            </Card>
          </Col>
        </Row>
      )}

      {summary?.is_admin && adminDashboard && (
        <Card style={{ ...cardStyle, background: panelBackground, marginBottom: 20 }} bodyStyle={{ padding: isMobile ? 14 : 20 }}>
          <Tabs
            activeKey={adminTab}
            onChange={setAdminTab}
            items={[
              {
                key: 'users',
                label: <span><TeamOutlined /> 用户 Token</span>,
                children: isMobile ? renderMobileUserList() : (
                  <Table
                    rowKey="user_id"
                    columns={userColumns}
                    dataSource={adminDashboard.user_summaries}
                    pagination={{ pageSize: 8 }}
                    scroll={{ x: 1100 }}
                  />
                ),
              },
              {
                key: 'recharges',
                label: <span><WalletOutlined /> 充值记录</span>,
                children: isMobile ? renderMobileRechargeList() : (
                  <Table
                    rowKey="id"
                    columns={rechargeColumns}
                    dataSource={adminDashboard.recharge_records}
                    pagination={{ pageSize: 8 }}
                    scroll={{ x: 980 }}
                  />
                ),
              },
              {
                key: 'transactions',
                label: <span><ReloadOutlined /> 最近流水</span>,
                children: isMobile ? renderMobileTransactionList(adminDashboard.recent_transactions) : (
                  <Table
                    rowKey="id"
                    columns={transactionColumns}
                    dataSource={adminDashboard.recent_transactions}
                    pagination={{ pageSize: 8 }}
                    scroll={{ x: 1160 }}
                  />
                ),
              },
              {
                key: 'pricing',
                label: <span><SettingOutlined /> 计费设置</span>,
                children: (
                  <Row gutter={[16, 16]}>
                    <Col xs={24} xl={12}>
                      <Card title="系统 Token 单价" style={{ borderRadius: 14 }}>
                        <Form form={pricingForm} layout="vertical" onFinish={handleUpdatePricing}>
                          <Form.Item name="input_price_per_million" label="输入 Token 单价（元 / 百万）" rules={[{ required: true, message: '请输入输入 Token 单价' }]}>
                            <InputNumber style={{ width: '100%' }} min={0.01} precision={2} />
                          </Form.Item>
                          <Form.Item name="output_price_per_million" label="输出 Token 单价（元 / 百万）" rules={[{ required: true, message: '请输入输出 Token 单价' }]}>
                            <InputNumber style={{ width: '100%' }} min={0.01} precision={2} />
                          </Form.Item>
                          <Descriptions column={1} size="small" labelStyle={{ width: 120 }}>
                            <Descriptions.Item label="当前折算说明">
                              {adminDashboard.pricing.exchange_rate_hint}
                            </Descriptions.Item>
                          </Descriptions>
                          <Button type="primary" htmlType="submit" icon={<SettingOutlined />} loading={pricingLoading} block style={{ marginTop: 16 }}>
                            更新计费价格
                          </Button>
                        </Form>
                      </Card>
                    </Col>
                    <Col xs={24} xl={12}>
                      <Card title="Hermes Token 估算系数" style={{ borderRadius: 14, marginBottom: 16 }}>
                        <Space direction="vertical" size={16} style={{ width: '100%' }}>
                          <Descriptions column={1} size="small" labelStyle={{ width: 100 }}>
                            <Descriptions.Item label="当前系数"><Tag color="blue" style={{ fontSize: 16 }}>x {hermesCoeff}</Tag></Descriptions.Item>
                            <Descriptions.Item label="说明">Hermes 每次调用：token 估算 = 基础估算 x 系数。默认 1.2，管理员可调整。</Descriptions.Item>
                          </Descriptions>
                          <Button icon={<SettingOutlined />} onClick={handleUpdateCoefficient} loading={coeffLoading} block>调整估算系数</Button>
                        </Space>
                      </Card>
                      <Card title="管理建议" style={{ borderRadius: 14 }}>
                        <List
                          dataSource={adminDashboard.recommended_actions}
                          locale={{ emptyText: '暂无建议' }}
                          renderItem={(item, index) => (
                            <List.Item>
                              <Space align="start">
                                <Tag color="blue">#{index + 1}</Tag>
                                <Text>{item}</Text>
                              </Space>
                            </List.Item>
                          )}
                        />
                      </Card>
                    </Col>
                  </Row>
                ),
              },
            ]}
          />
        </Card>
      )}

      <Modal
        title="模拟充值"
        open={isRechargeModalOpen}
        onCancel={() => setIsRechargeModalOpen(false)}
        onOk={handleRecharge}
        confirmLoading={rechargeLoading}
        width={isMobile ? '96%' : 560}
      >
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Text type="secondary">请选择充值金额，系统会按当前单价自动折算到账 Token。</Text>
          <Segmented
            block
            options={[
              ...(summary?.available_recharge_options || [10, 30, 50]).map(value => ({ label: `${value} 元`, value })),
              { label: '自定义', value: 'custom' },
            ]}
            value={selectedAmount}
            onChange={(value) => setSelectedAmount(value as number | 'custom')}
          />
          {selectedAmount === 'custom' && (
            <Form form={rechargeForm} layout="vertical">
              <Form.Item label="自定义金额（元）">
                <InputNumber value={customAmount} onChange={value => setCustomAmount(value)} min={summary?.recharge_rules.min_amount || 1} style={{ width: '100%' }} />
              </Form.Item>
            </Form>
          )}
          <Descriptions bordered column={1} size="small">
            <Descriptions.Item label="当前充值金额">¥ {moneyFormatter.format(rechargeAmount || 0)}</Descriptions.Item>
            <Descriptions.Item label="预计到账">{numberFormatter.format(estimatedTokens)} Token</Descriptions.Item>
            <Descriptions.Item label="折算说明">{summary?.recharge_rules.exchange_rate_hint}</Descriptions.Item>
          </Descriptions>
        </Space>
      </Modal>

      <Modal
        title="为用户增加 Token"
        open={isAdjustModalOpen}
        onCancel={() => setIsAdjustModalOpen(false)}
        onOk={handleAdjustUserTokens}
        confirmLoading={adjustLoading}
        width={isMobile ? '96%' : 620}
      >
        <Form form={adjustForm} layout="vertical">
          <Form.Item name="user_id" label="目标用户 ID" rules={[{ required: true, message: '请输入目标用户 ID' }]}>
            <InputNumber style={{ width: '100%' }} min={1} precision={0} placeholder="请输入用户 ID" />
          </Form.Item>
          <Form.Item name="millions" label="增加 Token 数量（百万）" rules={[{ required: true, message: '请输入增加数量' }]}>
            <InputNumber style={{ width: '100%' }} min={0.01} precision={2} placeholder="例如 1 表示增加 100 万 Token" />
          </Form.Item>
          <Form.Item name="description" label="备注说明">
            <TextArea rows={4} placeholder="请输入本次手动补充原因，例如：项目测试、专项支持、紧急补量等" />
          </Form.Item>
          <Alert showIcon type="info" message="Token 调整会立即生效" description="建议填写清晰备注，便于后续审计与流水追踪。" />
        </Form>
      </Modal>
    </div>
  );
};

const TokenUsagePage: React.FC = () => (
  <Card style={{ maxWidth: 860, margin: '48px auto', textAlign: 'center', borderRadius: 16 }}>
    <Title level={2}>流量统计暂时停用</Title>
    <Text type="secondary">该页面预留用于后续商业化运营与结算。当前飞书端的实际 Token 消耗请在 Hermes 中心的“用量统计”查看。</Text>
  </Card>
);

export default TokenUsagePage;
