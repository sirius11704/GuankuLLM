import React, { useEffect, useState } from 'react';
import {
  Row, Col, Card, Statistic, Typography, Calendar, Badge, Tag, Space,
  Button, message, Spin, Empty, List as AntList, Progress, Tooltip, Modal,
  Descriptions, Drawer, FloatButton, Input, Grid,
} from 'antd';
import {
  ProjectOutlined, CheckCircleOutlined, ClockCircleOutlined,
  BellOutlined, WarningOutlined, RightOutlined, BarChartOutlined,
  FundViewOutlined, BulbOutlined, FileTextOutlined,
  CloudOutlined, FireOutlined, SyncOutlined, AppstoreOutlined, RobotOutlined, ReloadOutlined,
} from '@ant-design/icons';
import { useUser } from '../context/UserContext';
import client from '../api/client';
import dayjs from 'dayjs';
import type { Dayjs } from 'dayjs';
import AIAssistant from './AIAssistant';

const { Title, Text, Paragraph } = Typography;
const { TextArea } = Input;
const { useBreakpoint } = Grid;

interface Task {
  id: number;
  name: string;
  status: string;
  project_id: number;
  end_time?: string;
  actual_end_time?: string;
  project_name?: string;
}

interface NewsItem {
  id: number;
  title: string;
  source: string;
  date: string;
  url: string;
  heat: number;
}

interface PolicyItem {
  id: number;
  title: string;
  dept: string;
  date: string;
  url: string;
  type: string;
}

interface NotificationItem {
  type: 'success' | 'info' | 'warning' | 'error' | 'primary';
  title: string;
  message: string;
  action: string;
}

interface KnowledgeItemSummary {
  id: number;
  title: string;
  content_summary: string;
  task_node?: string;
  is_manual: boolean;
  parsed_content?: string;
}

interface SuggestionData {
  advice: string;
  related_files: KnowledgeItemSummary[];
  manual_entries: KnowledgeItemSummary[];
}

interface CachedSuggestionItem extends SuggestionData {
  task_id: number;
  updated_at?: string;
}

interface RiskRecord {
  id: number;
  description: string;
  level: string;
  risk_type: string;
  project_name?: string;
  assignee_name?: string;
  progress_status?: string;
  current_progress?: string;
}

const statCardStyle: React.CSSProperties = {
  borderRadius: 12,
  boxShadow: '0 6px 18px rgba(0,0,0,0.06)',
};

const Dashboard: React.FC = () => {
  const { currentUserRole } = useUser();
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const [loading, setLoading] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [expandedTaskId, setExpandedTaskId] = useState<number | null>(null);
  const [suggestionLoading, setSuggestionLoading] = useState(false);
  const [refreshingSuggestionTaskId, setRefreshingSuggestionTaskId] = useState<number | null>(null);
  const [suggestions, setSuggestions] = useState<{ [key: number]: SuggestionData }>({});
  const [fileModalOpen, setFileModalOpen] = useState(false);
  const [selectedFile, setSelectedFile] = useState<KnowledgeItemSummary | null>(null);
  const [stats, setStats] = useState({ totalProjects: 0, todoToday: 0, completedMonthly: 0, handledRisksCount: 0, riskStats: [] as any[] });
  const [newsList, setNewsList] = useState<NewsItem[]>([]);
  const [policyList, setPolicyList] = useState<PolicyItem[]>([]);
  const [refreshingNews, setRefreshingNews] = useState(false);
  const [weatherData, setWeatherData] = useState<any>(null);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notificationDrawerVisible, setNotificationDrawerVisible] = useState(false);
  const [selectedDate, setSelectedDate] = useState<Dayjs>(dayjs());
  const [dailyTasks, setDailyTasks] = useState<Task[]>([]);
  const [unhandledRisks, setUnhandledRisks] = useState<RiskRecord[]>([]);
  const [returnModalVisible, setReturnModalVisible] = useState(false);
  const [selectedLog, setSelectedLog] = useState<{ id: number; projectId: number } | null>(null);
  const [returnReason, setReturnReason] = useState('');
  const [saveModalVisible, setSaveModalVisible] = useState(false);
  const [saveLogData, setSaveLogData] = useState<{ id: number; projectId: number; suggestedHours: number; userHours: number } | null>(null);
  const [saveRemarks, setSaveRemarks] = useState('');
  const [feedbackModalVisible, setFeedbackModalVisible] = useState(false);
  const [currentFeedbackLog, setCurrentFeedbackLog] = useState<any>(null);

  useEffect(() => {
    fetchWeather();
    const interval = setInterval(fetchWeather, 3600000);
    return () => clearInterval(interval);
  }, []);

  useEffect(() => {
    fetchStats();
    fetchNewsAndNotifications();
    fetchRisks();
    fetchSuggestionCache();
  }, [currentUserRole]);

  useEffect(() => {
    fetchDailyTasks(selectedDate);
  }, [selectedDate]);

  const fetchWeather = async () => {
    try {
      const res = await client.get('/dashboard/weather');
      setWeatherData(res.data);
    } catch {
      console.error('Failed to fetch weather');
    }
  };

  const fetchNewsAndNotifications = async (forceRefresh = false) => {
    if (forceRefresh) setRefreshingNews(true);
    try {
      const newsRes = await client.get(`/dashboard/news${forceRefresh ? '?refresh=true' : ''}`);
      setNewsList(newsRes.data.news || []);
      setPolicyList(newsRes.data.policies || []);
      const notifRes = await client.get('/dashboard/notifications');
      const notifs = notifRes.data.notifications || [];
      setNotifications(notifs);
      setUnreadCount(notifs.length);
    } catch {
      console.error('Failed to fetch notifications');
    } finally {
      if (forceRefresh) setRefreshingNews(false);
    }
  };

  const fetchSuggestionCache = async () => {
    try {
      const res = await client.get('/dashboard/task-suggestions');
      const items: CachedSuggestionItem[] = res.data?.items || [];
      const mapped = items.reduce((acc, item) => {
        acc[item.task_id] = {
          advice: item.advice,
          related_files: item.related_files || [],
          manual_entries: item.manual_entries || [],
        };
        return acc;
      }, {} as { [key: number]: SuggestionData });
      setSuggestions(mapped);
    } catch {
      console.error('Failed to fetch cached suggestions');
    }
  };

  const handleNotificationClick = (action: string) => {
    if (action === 'view_risk') window.location.hash = '#/risk';
    if (action === 'view_files') window.location.hash = '#/database';
  };

  const fetchStats = async () => {
    try {
      const res = await client.get('/dashboard/stats');
      setStats({
        totalProjects: res.data.project_count,
        todoToday: res.data.todo_today,
        completedMonthly: res.data.completed_monthly,
        handledRisksCount: res.data.handled_risks_count || 0,
        riskStats: res.data.risk_stats || [],
      });
    } catch {
      console.error('stats failed');
    }
  };

  const fetchDailyTasks = async (date: Dayjs) => {
    setLoading(true);
    try {
      const res = await client.get(`/dashboard/calendar-tasks?date=${date.format('YYYY-MM-DD')}`);
      setDailyTasks(res.data || []);
    } catch {
      console.error('calendar tasks failed');
    } finally {
      setLoading(false);
    }
  };

  const fetchRisks = async () => {
    try {
      const res = await client.get('/dashboard/risks-pending');
      setUnhandledRisks(res.data || []);
    } catch {
      console.error('risks failed');
    }
  };

  const handleToggleSuggestion = async (taskId: number) => {
    if (expandedTaskId === taskId) {
      setExpandedTaskId(null);
      return;
    }
    setExpandedTaskId(taskId);
    if (!suggestions[taskId]) {
      setSuggestionLoading(true);
      try {
        const res = await client.post('/dashboard/task-suggestion', { task_id: taskId });
        setSuggestions(prev => ({ ...prev, [taskId]: res.data }));
      } catch {
        message.error('获取工作建议失败');
      } finally {
        setSuggestionLoading(false);
      }
    }
  };

  const handleRefreshSuggestion = async (taskId: number) => {
    setRefreshingSuggestionTaskId(taskId);
    try {
      const res = await client.post('/dashboard/task-suggestion', { task_id: taskId });
      setSuggestions(prev => ({ ...prev, [taskId]: res.data }));
      message.success('工作建议已刷新');
    } catch {
      message.error('刷新工作建议失败');
    } finally {
      setRefreshingSuggestionTaskId(null);
    }
  };

  const handleOpenFile = (file: KnowledgeItemSummary) => {
    setSelectedFile(file);
    setFileModalOpen(true);
  };

  const handleReturnLog = async () => {
    if (!selectedLog || !returnReason) return;
    await client.post(`/projects/${selectedLog.projectId}/work-logs/${selectedLog.id}/return`, { reason: returnReason });
    setReturnModalVisible(false);
  };

  const handleSaveLog = async () => {
    if (!saveLogData || !saveRemarks) return;
    await client.post(`/projects/${saveLogData.projectId}/work-logs/${saveLogData.id}/save`, { remarks: saveRemarks });
    setSaveModalVisible(false);
  };

  const getProgressColor = (progress?: string) => {
    if (progress === '已完成') return 'green';
    if (progress === '处理中') return 'orange';
    return 'red';
  };

  return (
    <div style={{ padding: isMobile ? 12 : 24, background: '#f5f7fb', minHeight: '100%' }}>
      <div
        style={{
          marginBottom: 24,
          display: 'flex',
          flexDirection: isMobile ? 'column' : 'row',
          justifyContent: 'space-between',
          alignItems: isMobile ? 'stretch' : 'center',
          gap: 12,
        }}
      >
        <div>
          <Title level={3} style={{ marginBottom: 4 }}>工作台</Title>
          <Text type="secondary">今天是 {dayjs().format('YYYY年MM月DD日')}</Text>
        </div>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: isMobile ? 'flex-start' : 'center',
            background: '#ffffff',
            padding: isMobile ? '10px 12px' : '10px 16px',
            borderRadius: 12,
            boxShadow: '0 6px 18px rgba(0,0,0,0.06)',
          }}
        >
          <CloudOutlined style={{ fontSize: 22, color: '#1890ff', marginRight: 8 }} />
          <Text strong>{weatherData ? `${weatherData.city} ${weatherData.weather} ${weatherData.temp}` : '北京 晴 20°C'}</Text>
        </div>
      </div>

      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={24} sm={12} xl={6}>
          <Card style={{ ...statCardStyle, borderTop: '3px solid #1677ff' }} bodyStyle={{ padding: isMobile ? 18 : 24 }}>
            <Statistic title="负责/参与项目" value={stats.totalProjects} prefix={<ProjectOutlined style={{ color: '#1677ff' }} />} suffix="个" valueStyle={{ color: '#1677ff' }} />
          </Card>
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <Card style={{ ...statCardStyle, borderTop: '3px solid #fa8c16' }} bodyStyle={{ padding: isMobile ? 18 : 24 }}>
            <Statistic title="今日待办任务" value={stats.todoToday} prefix={<ClockCircleOutlined style={{ color: '#fa8c16' }} />} suffix="项" valueStyle={{ color: '#fa8c16' }} />
          </Card>
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <Card style={{ ...statCardStyle, borderTop: '3px solid #52c41a' }} bodyStyle={{ padding: isMobile ? 18 : 24 }}>
            <Statistic title="本月已完任务" value={stats.completedMonthly} prefix={<CheckCircleOutlined style={{ color: '#52c41a' }} />} suffix="项" valueStyle={{ color: '#52c41a' }} />
          </Card>
        </Col>
        <Col xs={24} sm={12} xl={6}>
          <Card style={{ ...statCardStyle, borderTop: '3px solid #722ed1' }} bodyStyle={{ padding: isMobile ? 18 : 24 }}>
            <Statistic title="消息提醒" value={unreadCount} prefix={<BellOutlined style={{ color: '#722ed1' }} />} suffix="条" valueStyle={{ color: '#722ed1' }} />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={24} xl={12}>
          <Card
            style={statCardStyle}
            bodyStyle={{ padding: isMobile ? 16 : 24 }}
            title={<Space wrap><FireOutlined style={{ color: '#ff4d4f' }} />今日要闻（中国新闻网）</Space>}
            extra={<Button type="text" icon={<SyncOutlined spin={refreshingNews} />} onClick={() => fetchNewsAndNotifications(true)}>{refreshingNews ? '刷新中' : '刷新'}</Button>}
          >
            <AntList
              dataSource={newsList}
              pagination={{ pageSize: 5, size: 'small' }}
              renderItem={item => (
                <AntList.Item>
                  <AntList.Item.Meta
                    title={<a href={item.url} target="_blank" rel="noopener noreferrer">{item.title}</a>}
                    description={<Space wrap><Tag>{item.source}</Tag><Text type="secondary">{item.date}</Text></Space>}
                  />
                </AntList.Item>
              )}
            />
          </Card>
        </Col>
        <Col xs={24} xl={12}>
          <Card style={statCardStyle} bodyStyle={{ padding: isMobile ? 16 : 24 }} title={<Space wrap><FileTextOutlined style={{ color: '#1890ff' }} />政策要闻（首都之窗）</Space>}>
            <AntList
              dataSource={policyList}
              pagination={{ pageSize: 5, size: 'small' }}
              renderItem={item => (
                <AntList.Item>
                  <AntList.Item.Meta
                    title={<a href={item.url} target="_blank" rel="noopener noreferrer">{item.title}</a>}
                    description={<Space wrap><Tag color="blue">{item.type}</Tag><Text type="secondary">{item.dept} | {item.date}</Text></Space>}
                  />
                </AntList.Item>
              )}
            />
          </Card>
        </Col>
      </Row>

      <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
        <Col xs={24} xl={8}>
          <Card style={statCardStyle} bodyStyle={{ padding: isMobile ? 12 : 24 }} title="工作日历">
            <Calendar fullscreen={false} onSelect={setSelectedDate} value={selectedDate} />
          </Card>
        </Col>
        <Col xs={24} xl={16}>
          <Card style={statCardStyle} bodyStyle={{ padding: isMobile ? 16 : 24 }} title={`${selectedDate.format('MM-DD')} 工作查询`} extra={<Badge count={dailyTasks.length} />}>
            {loading ? <Spin /> : dailyTasks.length === 0 ? <Empty description="今日无特定任务安排" /> : dailyTasks.map(item => (
              <div key={item.id} style={{ borderBottom: '1px solid #f0f0f0', padding: '12px 0' }}>
                <div style={{ display: 'flex', flexDirection: isMobile ? 'column' : 'row', justifyContent: 'space-between', gap: 12 }}>
                  <div>
                    <div style={{ fontWeight: 500, marginBottom: 4 }}>
                      {item.name} <Tag color={item.status === 'Completed' ? 'green' : 'blue'}>{item.status}</Tag>
                    </div>
                    <div style={{ color: 'rgba(0,0,0,.45)', fontSize: 14, lineHeight: 1.6 }}>
                      {`项目: ${item.project_name || '未命名项目'} | 截止: ${item.end_time ? dayjs(item.end_time).format('YYYY-MM-DD') : '无'}`}
                    </div>
                  </div>
                  <Space>
                    <Button block={isMobile} icon={<BulbOutlined />} onClick={() => handleToggleSuggestion(item.id)}>
                      {expandedTaskId === item.id ? '收起建议' : '工作建议'}
                    </Button>
                    {expandedTaskId === item.id && (
                      <Button
                        block={isMobile}
                        icon={<ReloadOutlined spin={refreshingSuggestionTaskId === item.id} />}
                        onClick={() => handleRefreshSuggestion(item.id)}
                        loading={refreshingSuggestionTaskId === item.id}
                      >
                        刷新
                      </Button>
                    )}
                  </Space>
                </div>
                {expandedTaskId === item.id && (
                  <div style={{ marginTop: 12, background: '#fafafa', padding: 12, borderRadius: 8 }}>
                    {suggestionLoading && !suggestions[item.id] ? (
                      <Spin size="small" />
                    ) : suggestions[item.id] ? (
                      <>
                        <Paragraph style={{ whiteSpace: 'pre-wrap', marginBottom: 8 }}>{suggestions[item.id].advice}</Paragraph>
                        {suggestions[item.id].related_files.map(file => (
                          <div key={file.id} style={{ marginBottom: 4 }}>
                            <a onClick={() => handleOpenFile(file)}>{file.title}</a>
                          </div>
                        ))}
                      </>
                    ) : null}
                  </div>
                )}
              </div>
            ))}
          </Card>
        </Col>
      </Row>

      <Card title="风险处理进度" style={{ ...statCardStyle, marginBottom: 24 }} bodyStyle={{ padding: isMobile ? 16 : 24 }}>
        <Row gutter={[24, 24]}>
          <Col xs={24} xl={12}>
            <div style={{ marginBottom: 16 }}>
              <Text strong><BarChartOutlined /> 各项目风险分布</Text>
            </div>
            {stats.riskStats.length > 0 ? stats.riskStats.map((stat: any) => (
              <div key={stat.name} style={{ marginBottom: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4, gap: 12 }}>
                  <Text>{stat.name}</Text>
                  <Text type="secondary">{stat.value}项</Text>
                </div>
                <Tooltip title={`${stat.name}: ${stat.value}个风险`}>
                  <Progress percent={Math.min(100, (stat.value / 10) * 100)} showInfo={false} strokeColor="#ff4d4f" />
                </Tooltip>
              </div>
            )) : <Empty description="暂无项目风险数据" image={Empty.PRESENTED_IMAGE_SIMPLE} />}
            <div style={{ marginTop: 16, paddingTop: 16, borderTop: '1px solid #f0f0f0' }}>
              <Statistic title="累计解决风险" value={stats.handledRisksCount} prefix={<CheckCircleOutlined style={{ color: '#52c41a' }} />} suffix="次" />
            </div>
          </Col>
          <Col xs={24} xl={12} style={{ borderLeft: isMobile ? 'none' : '1px solid #f0f0f0', paddingLeft: isMobile ? 0 : 24 }}>
            <div style={{ marginBottom: 16 }}>
              <Text strong><FundViewOutlined /> 风险处理进度</Text>
            </div>
            {unhandledRisks.length > 0 ? (
              <AntList
                rowKey="id"
                dataSource={unhandledRisks}
                pagination={{ pageSize: 5, size: 'small' }}
                renderItem={item => {
                  const progressText = item.progress_status || item.current_progress || '未处理';
                  return (
                    <AntList.Item
                      actions={isMobile ? [] : [
                        <Button key="detail" type="link" onClick={() => { window.location.href = `/risk?riskId=${item.id}`; }}>
                          查看详情 <RightOutlined />
                        </Button>,
                      ]}
                    >
                      <AntList.Item.Meta
                        avatar={<WarningOutlined style={{ color: '#f5222d', fontSize: 24 }} />}
                        title={
                          <Space wrap>
                            <Text style={{ color: '#f5222d' }}>{item.risk_type} - {item.level}</Text>
                            <Tag color={getProgressColor(progressText)}>{progressText}</Tag>
                          </Space>
                        }
                        description={
                          <div>
                            <div style={{ marginBottom: 4 }}>
                              <Space wrap>
                                <Tag color="blue">{item.project_name}</Tag>
                                {item.assignee_name && <Tag color="purple">负责人：{item.assignee_name}</Tag>}
                              </Space>
                            </div>
                            <Text type="secondary">{item.description}</Text>
                            {isMobile && (
                              <div style={{ marginTop: 10 }}>
                                <Button block type="link" onClick={() => { window.location.href = `/risk?riskId=${item.id}`; }}>
                                  查看详情 <RightOutlined />
                                </Button>
                              </div>
                            )}
                          </div>
                        }
                      />
                    </AntList.Item>
                  );
                }}
              />
            ) : (
              <div style={{ textAlign: 'center', padding: 20 }}>
                <Text type="secondary">当前无高风险预警</Text>
              </div>
            )}
          </Col>
        </Row>
      </Card>

      <Drawer title="消息通知" placement="right" width={isMobile ? '100%' : 420} onClose={() => setNotificationDrawerVisible(false)} open={notificationDrawerVisible}>
        <AntList
          dataSource={notifications}
          renderItem={item => (
            <AntList.Item onClick={() => handleNotificationClick(item.action)} style={{ cursor: 'pointer' }}>
              <AntList.Item.Meta avatar={<BellOutlined style={{ color: '#1890ff', fontSize: 24 }} />} title={item.title} description={item.message} />
            </AntList.Item>
          )}
        />
      </Drawer>

      <Modal title="文档详情" open={fileModalOpen} onCancel={() => setFileModalOpen(false)} width={isMobile ? '96%' : 720} footer={[<Button key="close" onClick={() => setFileModalOpen(false)}>关闭</Button>]}> 
        {selectedFile && (
          <Descriptions bordered column={1}>
            <Descriptions.Item label="标题">{selectedFile.title}</Descriptions.Item>
            <Descriptions.Item label="摘要/内容">
              <div style={{ whiteSpace: 'pre-wrap' }}>{selectedFile.parsed_content || selectedFile.content_summary}</div>
            </Descriptions.Item>
          </Descriptions>
        )}
      </Modal>

      <Modal title="退回日志" open={returnModalVisible} onOk={handleReturnLog} onCancel={() => setReturnModalVisible(false)} width={isMobile ? '96%' : 520}>
        <TextArea rows={4} value={returnReason} onChange={(e) => setReturnReason(e.target.value)} />
      </Modal>

      <Modal title="审核并归档日志" open={saveModalVisible} onOk={handleSaveLog} onCancel={() => setSaveModalVisible(false)} width={isMobile ? '96%' : 520}>
        <TextArea rows={4} value={saveRemarks} onChange={(e) => setSaveRemarks(e.target.value)} />
      </Modal>

      <Modal title="AI 综合评价详情" open={feedbackModalVisible} onCancel={() => setFeedbackModalVisible(false)} width={isMobile ? '96%' : 720} footer={[<Button key="close" onClick={() => setFeedbackModalVisible(false)}>关闭</Button>]}> 
        {currentFeedbackLog && <div>{currentFeedbackLog.feedback || currentFeedbackLog.suggestions}</div>}
      </Modal>

      <FloatButton.Group trigger="click" type="primary" icon={<AppstoreOutlined />} style={{ right: isMobile ? 16 : 24, bottom: isMobile ? 16 : 24 }}>
        <FloatButton icon={<BellOutlined />} tooltip={<div>提醒</div>} badge={{ count: unreadCount }} onClick={() => setNotificationDrawerVisible(true)} />
        <FloatButton icon={<RobotOutlined />} tooltip={<div>AI 助手</div>} onClick={() => setAssistantOpen(true)} />
      </FloatButton.Group>

      <AIAssistant open={assistantOpen} onOpenChange={setAssistantOpen} hideTrigger />
    </div>
  );
};

export default Dashboard;
