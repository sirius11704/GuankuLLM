import React, { useEffect, useMemo, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Card, Tabs, Button, Table, Tag, Timeline, List, Form, Input, DatePicker, message, Row, Col, Statistic, Alert, Spin, Divider, Select, Modal, Upload, Popconfirm, Space, Avatar, Typography, Progress } from 'antd';
import CustomGantt from './CustomGantt';
import MermaidChart from './MermaidChart';
import CostEstimation from './CostEstimation';
import ContractManager from './ContractManager';
import { ArrowLeftOutlined, ClockCircleOutlined, UserOutlined, RobotOutlined, EditOutlined, PlusOutlined, DeleteOutlined, UploadOutlined, FileOutlined, BulbOutlined, TeamOutlined, FileTextOutlined, CalendarOutlined, EnvironmentOutlined, AppstoreOutlined, BankOutlined, FlagOutlined, ReloadOutlined } from '@ant-design/icons';
import client from '../api/client';
import { useUser, UserRole } from '../context/UserContext';
import type { Project, PersonnelPlanItem, ProjectWorkflow, User, Task, WorkLog, WorkLogCreate, DailyReminder, ParticipatingUnit } from '../types';
import dayjs from 'dayjs';
import ReactECharts from 'echarts-for-react';

const { Option } = Select;
const { Title, Text } = Typography;

const pageStyle: React.CSSProperties = {
  minHeight: '100%',
  padding: 24,
  background: '#f5f7fb',
};

const panelCardStyle: React.CSSProperties = {
  borderRadius: 16,
  boxShadow: '0 8px 24px rgba(15, 23, 42, 0.08)',
  border: '1px solid rgba(148, 163, 184, 0.14)',
};

const sectionCardStyle: React.CSSProperties = {
  ...panelCardStyle,
  marginBottom: 16,
};

const metricCardStyle = (topColor: string): React.CSSProperties => ({
  ...panelCardStyle,
  borderTop: `4px solid ${topColor}`,
});

const infoItemStyle: React.CSSProperties = {
  padding: '10px 0',
  borderBottom: '1px solid #f0f3f8',
};

const fileCardStyle: React.CSSProperties = {
  borderRadius: 12,
  border: '1px solid #e6edf7',
  background: '#f8fbff',
  padding: 16,
  height: '100%',
};

const ProjectDetail: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { currentUserRole } = useUser();
  const [project, setProject] = useState<Project | null>(null);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [logs, setLogs] = useState<WorkLog[]>([]);
  const [activeTab, setActiveTab] = useState('1');
  
  // New AI features state
  const [personnel, setPersonnel] = useState<PersonnelPlanItem[]>([]);
  const [workflow, setWorkflow] = useState<ProjectWorkflow | null>(null);
  const [reminders, setReminders] = useState<(string | DailyReminder)[]>([]);
  const [participatingUnits, setParticipatingUnits] = useState<ParticipatingUnit[]>([]);
  const [loading, setLoading] = useState(false);
  const [personnelChart, setPersonnelChart] = useState<string>("");

  // Task Assignment & Management
  const [users, setUsers] = useState<User[]>([]);
  const [assignModalVisible, setAssignModalVisible] = useState(false);
  const [taskModalVisible, setTaskModalVisible] = useState(false);
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [selectedUserId, setSelectedUserId] = useState<number | null>(null);
  const [taskForm] = Form.useForm();

  // Participating Unit Form
  const [unitForm] = Form.useForm();
  const [unitModalVisible, setUnitModalVisible] = useState(false);

  // Work Log Form
  const [logForm] = Form.useForm();
  const [logFormVisible, setLogFormVisible] = useState(false);

  // Personnel Plan Form
  const [personnelForm] = Form.useForm();
  const [personnelModalVisible, setPersonnelModalVisible] = useState(false);
  const [selectedPersonnel, setSelectedPersonnel] = useState<PersonnelPlanItem | null>(null);
  
  // Recommendation State
  const [recommendModalVisible, setRecommendModalVisible] = useState(false);
  const [recommendations, setRecommendations] = useState<any[]>([]);
  const [recommending, setRecommending] = useState(false);
  const [targetPersonnelItem, setTargetPersonnelItem] = useState<PersonnelPlanItem | null>(null);
  
  const [chartModalVisible, setChartModalVisible] = useState(false);

  // Progress Stats
  const [progressStats, setProgressStats] = useState<any>(null);
  const [completionModalVisible, setCompletionModalVisible] = useState(false);
  const [completingTaskId, setCompletingTaskId] = useState<string | null>(null);
  const [completionDate, setCompletionDate] = useState<dayjs.Dayjs | null>(dayjs());

  // WBS task ownership is intentionally derived from the project personnel
  // plan, never from the global user directory.
  const projectAssignmentUsers = useMemo(() => {
    const byId = new Map<number, User>();
    personnel.forEach(item => (item.assigned_users || []).forEach(person => {
      if (person?.id) byId.set(person.id, person);
    }));
    return Array.from(byId.values()).filter(user => user.is_active !== false);
  }, [personnel]);

  useEffect(() => {
    console.log("ProjectDetail loaded - Using CustomGantt");
    if (id) {
      fetchProject();
      fetchTasks();
      fetchLogs();
      fetchReminders();
      fetchPersonnel();
      fetchWorkflow();
      fetchUsers();
      fetchParticipatingUnits();
      fetchProgressStats();
    }
  }, [id]);

  const fetchProgressStats = async () => {
    try {
        const res = await client.get(`/projects/${id}/progress-stats`);
        setProgressStats(res.data);
    } catch (err) {
        console.error("Failed to fetch stats");
    }
  };

  const fetchUsers = async () => {
    try {
      const res = await client.get<User[]>('/users/');
      setUsers(res.data);
    } catch (err) {
      console.error("Failed to fetch users");
    }
  };

  const fetchParticipatingUnits = async () => {
    try {
      const res = await client.get<ParticipatingUnit[]>(`/projects/${id}/participating-units`);
      setParticipatingUnits(res.data);
    } catch (err) {
      console.error("Failed to fetch participating units");
    }
  };

  const fetchProject = async () => {
    try {
      const res = await client.get<Project>(`/projects/${id}`);
      setProject(res.data);
    } catch (err) {
      message.error("加载项目详情失败");
    }
  };

  const fetchTasks = async () => {
    try {
      const res = await client.get<Task[]>(`/projects/${id}/tasks`);
      setTasks(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchPersonnel = async () => {
    try {
      const res = await client.get<PersonnelPlanItem[]>(`/projects/${id}/personnel`);
      setPersonnel(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchWorkflow = async () => {
    try {
      const res = await client.get<ProjectWorkflow>(`/projects/${id}/workflow`);
      setWorkflow(res.data);
    } catch (err) {
      // Workflow might not exist yet, which is fine
      console.log("No workflow found or error fetching");
    }
  };

  const fetchLogs = async () => {
    try {
      const res = await client.get<WorkLog[]>(`/projects/${id}/work-logs`);
      setLogs(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchReminders = async () => {
    try {
      const res = await client.get<(string | DailyReminder)[]>(`/projects/${id}/daily-reminders`);
      if (Array.isArray(res.data)) {
        setReminders(res.data);
      } else {
        setReminders([]);
      }
    } catch (err) {
      console.error(err);
      setReminders([]);
    }
  };

  const handleFileUpload = async (options: any, onSuccessCallback?: (path: string) => void) => {
    const { onSuccess, onError, file } = options;
    const formData = new FormData();
    formData.append('file', file);
    try {
      const res = await client.post('/projects/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      message.success(`${file.name} 上传成功`);
      if (onSuccessCallback) onSuccessCallback(res.data.path);
      onSuccess(res.data);
    } catch (err) {
      console.error(err);
      message.error('上传失败');
      onError(err);
    }
  };

  const handleTaskClick = async (taskId: string) => {
    const task = tasks.find(t => t.id.toString() === taskId);
    if (!task) return;

    if (task.status !== 'Completed') {
        // Opening modal to confirm completion
        setCompletingTaskId(taskId);
        setCompletionDate(task.end_time ? dayjs(task.end_time) : dayjs());
        setCompletionModalVisible(true);
    } else {
        // Reverting to Pending
        try {
            await client.patch(`/tasks/${taskId}`, { status: 'Pending', actual_end_time: null });
            message.success(`任务状态已重置为: Pending`);
            fetchTasks();
            fetchProgressStats();
        } catch (err) {
            message.error("更新任务状态失败");
        }
    }
  };

  const confirmCompletion = async () => {
    if (!completingTaskId) return;
    try {
        await client.patch(`/tasks/${completingTaskId}`, { 
            status: 'Completed',
            actual_end_time: completionDate ? completionDate.format('YYYY-MM-DD HH:mm:ss') : new Date().toISOString()
        });
        message.success("任务标记为完成");
        setCompletionModalVisible(false);
        fetchTasks();
        fetchProgressStats();
    } catch (err) {
        message.error("操作失败");
    }
  };

  const handleAddUnit = async (values: any) => {
    try {
        await client.post(`/projects/${id}/participating-units`, values);
        message.success("参建单位添加成功");
        setUnitModalVisible(false);
        unitForm.resetFields();
        fetchParticipatingUnits();
    } catch (err) {
        message.error("添加失败");
    }
  };

  const handleCreateOrUpdateTask = async (values: any) => {
      try {
          const taskData = {
              ...values,
              project_id: parseInt(id!),
              start_time: values.start_time ? values.start_time.format('YYYY-MM-DD HH:mm:ss') : null,
              end_time: values.end_time ? values.end_time.format('YYYY-MM-DD HH:mm:ss') : null,
              predecessor_ids: Array.isArray(values.predecessor_ids) ? values.predecessor_ids.join(',') : values.predecessor_ids
          };

          if (selectedTask) {
              await client.patch(`/tasks/${selectedTask.id}`, taskData);
              message.success("任务更新成功");
          } else {
              await client.post(`/projects/${id}/tasks`, taskData);
              message.success("任务创建成功");
          }
          setTaskModalVisible(false);
          setSelectedTask(null);
          taskForm.resetFields();
          fetchTasks();
      } catch (err) {
          console.error(err);
          message.error("操作失败");
      }
  };

  const handleDeleteTask = async (taskId: number) => {
      try {
          await client.delete(`/tasks/${taskId}`);
          message.success("任务删除成功");
          fetchTasks();
      } catch (err) {
          message.error("删除失败");
      }
  };

  const openTaskModal = (task?: Task) => {
      if (task) {
          setSelectedTask(task);
          taskForm.setFieldsValue({
              ...task,
              start_time: task.start_time ? dayjs(task.start_time) : null,
              end_time: task.end_time ? dayjs(task.end_time) : null,
              predecessor_ids: task.predecessor_ids ? task.predecessor_ids.split(',') : []
          });
      } else {
          setSelectedTask(null);
          taskForm.resetFields();
      }
      setTaskModalVisible(true);
  };

  const handleGenerateWBS = async () => {
        setLoading(true);
        try {
          const res = await client.post<Task[]>(`/projects/${id}/generate-wbs`);
          setTasks(res.data);
          message.success("WBS 任务分解表已自动生成");
        } catch (err) {
          message.error("生成失败");
        } finally {
          setLoading(false);
        }
    };

    const handleUploadWBS = async (info: any) => {
        const formData = new FormData();
        formData.append('file', info.file);
        
        setLoading(true);
        const loadingMsg = message.loading("正在分析文件生成WBS...", 0);
        try {
            const res = await client.post(`/projects/${id}/upload-wbs`, formData, {
                headers: { 'Content-Type': 'multipart/form-data' }
            });
            loadingMsg();
            setTasks(res.data);
            message.success("WBS 生成成功");
        } catch (err) {
            loadingMsg();
            message.error("生成失败");
        } finally {
            setLoading(false);
        }
    };

  const handleGeneratePersonnel = async () => {
    setLoading(true);
    try {
      const res = await client.post<PersonnelPlanItem[]>(`/projects/${id}/generate-personnel`);
      setPersonnel(res.data);
      message.success("人员分工表已重新生成");
      setPersonnelChart("");
    } catch (err) {
      message.error("生成失败");
    } finally {
      setLoading(false);
    }
  };

  const handleGeneratePersonnelChart = async () => {
    setLoading(true);
    try {
        const res = await client.post<{mermaid_code: string}>(`/projects/${id}/generate-personnel-chart`);
        setPersonnelChart(res.data.mermaid_code);
        message.success("架构图生成成功");
    } catch (err) {
        message.error("生成失败，请检查是否已完善人员分工");
    } finally {
        setLoading(false);
    }
  };

  const handleAddOrUpdatePersonnel = async (values: any) => {
    try {
        const payload = {
            ...values,
            project_id: parseInt(id!)
        };
        if (selectedPersonnel) {
             // For update, we use the patch endpoint but only for non-assignment fields if we want strict separation, 
             // but here we can just update role/resp/count. 
             // Note: The patch endpoint handles assignments separately via assigned_user_ids usually, 
             // but we can also update basic info.
             await client.patch(`/projects/personnel/${selectedPersonnel.id}`, payload);
             message.success("修改成功");
        } else {
             await client.post(`/projects/${id}/personnel-items`, payload);
             message.success("添加成功");
        }
        setPersonnelModalVisible(false);
        personnelForm.resetFields();
        setSelectedPersonnel(null);
        fetchPersonnel();
    } catch (err) {
        message.error("操作失败");
    }
  };

  const handleDeletePersonnel = async (itemId: number) => {
      try {
          await client.delete(`/projects/personnel/${itemId}`);
          message.success("删除成功");
          fetchPersonnel();
      } catch (err) {
          message.error("删除失败");
      }
  };

  const openPersonnelModal = (item?: PersonnelPlanItem) => {
      if (item) {
          setSelectedPersonnel(item);
          personnelForm.setFieldsValue(item);
      } else {
          setSelectedPersonnel(null);
          personnelForm.resetFields();
      }
      setPersonnelModalVisible(true);
  };
  
  const handleAssignPersonnel = async (itemId: number, userIds: number[]) => {
      try {
          await client.patch(`/projects/personnel/${itemId}`, { assigned_user_ids: userIds });
          message.success("人员已分配");
          fetchPersonnel(); 
      } catch (err) {
          message.error("分配失败");
      }
  };

  const handleGenerateWorkflow = async () => {
    setLoading(true);
    try {
      const res = await client.post<ProjectWorkflow>(`/projects/${id}/generate-workflow`);
      setWorkflow(res.data);
      message.success("前期手续流程图已生成");
    } catch (err) {
      message.error("生成失败");
    } finally {
      setLoading(false);
    }
  };

  const handleAssignTask = (task: Task) => {
    setSelectedTask(task);
    setSelectedUserId(task.assignee_id || null);
    setAssignModalVisible(true);
  };

  const submitAssignTask = async () => {
    if (!selectedTask) return;
    try {
      await client.patch(`/tasks/${selectedTask.id}`, { assignee_id: selectedUserId });
      message.success("任务负责人已更新");
      setAssignModalVisible(false);
      fetchTasks();
    } catch (err) {
      message.error("分配失败：负责人必须先在本项目人员分工中设置");
    }
  };

  const handleLogAssist = async () => {
    const currentContent = logForm.getFieldValue("content");
    if (!currentContent) {
      return message.warning("请先输入简要记录，AI将为您扩写");
    }
    setLoading(true);
    try {
      const res = await client.post<{content: string}>(`/projects/${id}/generate-log-assist`, { content: currentContent });
      logForm.setFieldsValue({ content: res.data.content });
      message.success("日志已智能优化");
    } catch (err) {
      message.error("生成失败");
    } finally {
      setLoading(false);
    }
  };

  const handleAddLog = async (values: any) => {
    if (!id) return;
    const newLog: WorkLogCreate = {
      project_id: parseInt(id),
      user_name: "当前用户", // Should come from context
      log_date: values.log_date.format('YYYY-MM-DD'),
      content: values.content
    };
    try {
      await client.post(`/projects/${id}/work-logs`, newLog);
      message.success("日志已存档并完成AI分析");
      logForm.resetFields();
      fetchLogs();
      fetchReminders(); // Refresh reminders as they depend on log analysis
    } catch (err) {
      message.error("保存日志失败");
    }
  };

  const handleDeleteLog = async (logId: number) => {
      try {
          await client.delete(`/work-logs/${logId}`);
          message.success("日志已删除");
          fetchLogs();
      } catch (err) {
          message.error("删除失败");
      }
  };

  // Chart Helpers
  const ganttTasks = tasks.filter(t => t.start_time && t.end_time).map(t => ({
    id: t.id.toString(),
    name: t.name,
    start: new Date(t.start_time!),
    end: new Date(t.end_time!),
    actualStart: t.actual_start_time ? new Date(t.actual_start_time) : (t.actual_end_time ? new Date(t.start_time!) : undefined),
    actualEnd: t.actual_end_time ? new Date(t.actual_end_time) : undefined,
    progress: t.status === 'Completed' ? 100 : 0,
  }));

  const renderOverview = () => {
    const completedTasks = tasks.filter(t => t.status === 'Completed').length;
    const totalTasks = tasks.length;
    const progressPercent = totalTasks > 0 ? Math.round((completedTasks / totalTasks) * 100) : 0;
    const pendingTasks = totalTasks - completedTasks;

    const basicInfo = [
      { label: '项目名称', value: project?.name, icon: <AppstoreOutlined style={{ color: '#1677ff' }} /> },
      { label: '项目类型', value: project?.project_type, icon: <Tag color="blue">类型</Tag> },
      { label: '项目地点', value: project?.location, icon: <EnvironmentOutlined style={{ color: '#13c2c2' }} /> },
      { label: '行业类型', value: project?.industry_type, icon: <BankOutlined style={{ color: '#722ed1' }} /> },
      { label: '项目国家码', value: project?.country_code, icon: <FlagOutlined style={{ color: '#fa8c16' }} /> },
      { label: '投资规模', value: project?.investment_scale ? `${project.investment_scale} 万元` : '-', icon: <Text strong style={{ color: '#1677ff' }}>¥</Text> },
      { label: '合同金额', value: project?.contract_amount ? `${project.contract_amount} 万元` : '-', icon: <Text strong style={{ color: '#52c41a' }}>￥</Text> },
      { label: '资金来源', value: project?.investment_source, icon: <BankOutlined style={{ color: '#52c41a' }} /> },
    ];

    const constructionInfo = [
      { label: '建设单位', value: project?.construction_unit_name },
      { label: '单位类型', value: project?.construction_unit_type },
      { label: '统一信用代码', value: project?.construction_unit_credit_code },
      { label: '地址', value: project?.construction_unit_address },
      { label: '负责人', value: project?.construction_unit_manager },
      { label: '联系方式', value: project?.construction_unit_manager_contact },
      { label: '立项部门', value: project?.approval_department },
    ];

    const files = [
      {
        title: '立项核准文件',
        path: project?.approval_file_path,
        field: 'approval_file_path',
      },
      {
        title: '资金批复文件',
        path: project?.fund_approval_file_path,
        field: 'fund_approval_file_path',
      },
      {
        title: '规划许可文件',
        path: project?.planning_permit_file_path,
        field: 'planning_permit_file_path',
      },
      {
        title: '施工许可文件',
        path: project?.construction_permit_file_path,
        field: 'construction_permit_file_path',
      },
    ];

    return (
      <div>
        <div style={{ marginBottom: 24 }}>
          <Card style={{ ...panelCardStyle, overflow: 'hidden' }} bodyStyle={{ padding: 0 }}>
            <div
              style={{
                padding: '28px 32px',
                background: 'linear-gradient(135deg, #1677ff 0%, #4096ff 52%, #69b1ff 100%)',
                color: '#fff',
              }}
            >
              <Row gutter={[24, 24]} align="middle">
                <Col xs={24} lg={16}>
                  <Space direction="vertical" size={10} style={{ width: '100%' }}>
                    <Space wrap>
                      <Tag color="rgba(255,255,255,0.22)" style={{ color: '#fff', border: 'none', padding: '4px 10px', borderRadius: 999 }}>
                        项目管理
                      </Tag>
                      <Tag color={project?.status === 'Completed' ? 'success' : 'processing'} style={{ borderRadius: 999, padding: '4px 10px' }}>
                        {project?.status || '进行中'}
                      </Tag>
                    </Space>
                    <Title level={2} style={{ margin: 0, color: '#fff' }}>
                      {project?.name || '项目详情'}
                    </Title>
                    <Text style={{ color: 'rgba(255,255,255,0.88)', fontSize: 15 }}>
                      查看项目基础资料、参建单位、智能提醒与进度概况，界面风格已与工作台及项目列表保持一致。
                    </Text>
                    <Space wrap size={[12, 12]}>
                      <Tag color="rgba(255,255,255,0.18)" style={{ color: '#fff', border: 'none', padding: '6px 12px', borderRadius: 999 }}>
                        <CalendarOutlined /> {project?.start_date || '-'} 至 {project?.end_date || '-'}
                      </Tag>
                      <Tag color="rgba(255,255,255,0.18)" style={{ color: '#fff', border: 'none', padding: '6px 12px', borderRadius: 999 }}>
                        <UserOutlined /> 项目负责人：{project?.manager_name || '-'}
                      </Tag>
                      <Tag color="rgba(255,255,255,0.18)" style={{ color: '#fff', border: 'none', padding: '6px 12px', borderRadius: 999 }}>
                        <EnvironmentOutlined /> {project?.location || '未填写地点'}
                      </Tag>
                    </Space>
                  </Space>
                </Col>
                <Col xs={24} lg={8}>
                  <Row gutter={[12, 12]}>
                    <Col span={12}>
                      <Card bordered={false} style={{ borderRadius: 14, background: 'rgba(255,255,255,0.16)', color: '#fff' }} bodyStyle={{ padding: 18 }}>
                        <Statistic title={<span style={{ color: 'rgba(255,255,255,0.78)' }}>任务总数</span>} value={totalTasks} valueStyle={{ color: '#fff' }} />
                      </Card>
                    </Col>
                    <Col span={12}>
                      <Card bordered={false} style={{ borderRadius: 14, background: 'rgba(255,255,255,0.16)', color: '#fff' }} bodyStyle={{ padding: 18 }}>
                        <Statistic title={<span style={{ color: 'rgba(255,255,255,0.78)' }}>已完成</span>} value={completedTasks} valueStyle={{ color: '#fff' }} />
                      </Card>
                    </Col>
                    <Col span={12}>
                      <Card bordered={false} style={{ borderRadius: 14, background: 'rgba(255,255,255,0.16)', color: '#fff' }} bodyStyle={{ padding: 18 }}>
                        <Statistic title={<span style={{ color: 'rgba(255,255,255,0.78)' }}>待完成</span>} value={pendingTasks >= 0 ? pendingTasks : 0} valueStyle={{ color: '#fff' }} />
                      </Card>
                    </Col>
                    <Col span={12}>
                      <Card bordered={false} style={{ borderRadius: 14, background: 'rgba(255,255,255,0.16)', color: '#fff' }} bodyStyle={{ padding: 18 }}>
                        <Statistic title={<span style={{ color: 'rgba(255,255,255,0.78)' }}>完成率</span>} value={progressPercent} suffix="%" valueStyle={{ color: '#fff' }} />
                      </Card>
                    </Col>
                  </Row>
                </Col>
              </Row>
            </div>
          </Card>
        </div>

        <Row gutter={[16, 16]} style={{ marginBottom: 8 }}>
          <Col xs={24} md={8}>
            <Card style={metricCardStyle('#1677ff')}>
              <Statistic title="项目总任务" value={totalTasks} prefix={<FileOutlined style={{ color: '#1677ff' }} />} />
            </Card>
          </Col>
          <Col xs={24} md={8}>
            <Card style={metricCardStyle('#52c41a')}>
              <Statistic title="已完成任务" value={completedTasks} prefix={<ClockCircleOutlined style={{ color: '#52c41a' }} />} />
            </Card>
          </Col>
          <Col xs={24} md={8}>
            <Card style={metricCardStyle('#fa8c16')}>
              <Statistic title="当前整体进度" value={progressPercent} suffix="%" prefix={<CalendarOutlined style={{ color: '#fa8c16' }} />} />
            </Card>
          </Col>
        </Row>

        <Row gutter={[16, 16]}>
          <Col xs={24} xl={16}>
            <Card
              title="项目基本信息"
              style={sectionCardStyle}
              extra={<Tag color="processing">基础档案</Tag>}
            >
              <Row gutter={[24, 8]}>
                <Col xs={24} lg={12}>
                  {basicInfo.map(item => (
                    <div key={item.label} style={infoItemStyle}>
                      <Space align="start" size={12}>
                        <span style={{ marginTop: 2 }}>{item.icon}</span>
                        <div>
                          <Text type="secondary">{item.label}</Text>
                          <div style={{ marginTop: 4 }}>
                            <Text strong>{item.value || '-'}</Text>
                          </div>
                        </div>
                      </Space>
                    </div>
                  ))}
                </Col>
                <Col xs={24} lg={12}>
                  {constructionInfo.map(item => (
                    <div key={item.label} style={infoItemStyle}>
                      <Text type="secondary">{item.label}</Text>
                      <div style={{ marginTop: 4 }}>
                        <Text strong>{item.value || '-'}</Text>
                      </div>
                    </div>
                  ))}
                </Col>
              </Row>

              <Divider style={{ margin: '28px 0 20px' }}>项目概况</Divider>
              <Card bordered={false} style={{ borderRadius: 12, background: '#f8fbff', marginBottom: 20 }}>
                <Text style={{ whiteSpace: 'pre-wrap', lineHeight: 1.8 }}>
                  {project?.overview || '暂无概况'}
                </Text>
              </Card>

              <Divider style={{ margin: '24px 0 20px' }}>系统信息</Divider>
              <Space wrap size={[12, 12]}>
                <Tag color="blue" style={{ padding: '6px 12px', borderRadius: 999 }}>
                  系统负责人：{project?.manager_name || '-'}
                </Tag>
                <Tag color={project?.status === 'Completed' ? 'success' : 'orange'} style={{ padding: '6px 12px', borderRadius: 999 }}>
                  当前状态：{project?.status || '-'}
                </Tag>
                <Tag color="cyan" style={{ padding: '6px 12px', borderRadius: 999 }}>
                  起止时间：{project?.start_date || '-'} 至 {project?.end_date || '-'}
                </Tag>
              </Space>
            </Card>

            <Card
              title="关键文件"
              style={sectionCardStyle}
              extra={<Text type="secondary">统一按卡片样式展示上传与下载入口</Text>}
            >
              <Row gutter={[16, 16]}>
                {files.map(file => (
                  <Col xs={24} sm={12} key={file.field}>
                    <div style={fileCardStyle}>
                      <Space direction="vertical" size={12} style={{ width: '100%' }}>
                        <Space>
                          <FileOutlined style={{ color: '#1677ff' }} />
                          <Text strong>{file.title}</Text>
                        </Space>
                        {file.path ? (
                          <a href={file.path} target="_blank" rel="noopener noreferrer">下载文件</a>
                        ) : (
                          <Text type="secondary">未上传</Text>
                        )}
                        <Upload
                          showUploadList={false}
                          customRequest={(opts) => handleFileUpload(opts, (path) => {
                            if (project) setProject({ ...project, [file.field]: path });
                            client.patch(`/projects/${id}`, { [file.field]: path });
                          })}
                        >
                          <Button size="small" icon={<UploadOutlined />}>上传文件</Button>
                        </Upload>
                      </Space>
                    </div>
                  </Col>
                ))}
              </Row>
            </Card>

            <Card
              title="参建单位"
              style={sectionCardStyle}
              extra={<Button type="primary" size="small" icon={<PlusOutlined />} onClick={() => setUnitModalVisible(true)}>添加</Button>}
            >
              <Table
                dataSource={participatingUnits}
                rowKey="id"
                pagination={false}
                columns={[
                  { title: '单位名称', dataIndex: 'name' },
                  { title: '服务内容', dataIndex: 'service_content' },
                  { title: '联系人', dataIndex: 'contact_person' },
                  { title: '联系方式', dataIndex: 'contact_info' },
                  {
                    title: '合同',
                    dataIndex: 'contract_file_path',
                    render: (text) => text ? <a href={text} target="_blank" rel="noopener noreferrer"><FileOutlined /> 下载</a> : '未上传'
                  }
                ]}
                scroll={{ x: 900 }}
              />
            </Card>

            <Card
              title="今日智能提醒 (AI)"
              style={sectionCardStyle}
              extra={<Button size="small" icon={<ReloadOutlined />} onClick={fetchReminders}>刷新</Button>}
            >
              {reminders.length > 0 ? (
                <Space direction="vertical" size={12} style={{ width: '100%' }}>
                  {reminders.map((r, idx) => {
                    let msg = `提醒 ${idx + 1}`;
                    let desc = '';

                    if (typeof r === 'string') {
                      desc = r;
                    } else {
                      msg = r.task || r.focus || msg;
                      desc = r.description || '';
                    }

                    return (
                      <Alert
                        key={idx}
                        message={msg}
                        description={desc}
                        type="info"
                        showIcon
                        style={{ borderRadius: 12, marginBottom: 0 }}
                      />
                    );
                  })}
                </Space>
              ) : <Text type="secondary">暂无提醒或正在生成...</Text>}
            </Card>
          </Col>

          <Col xs={24} xl={8}>
            <Card title="项目进度" style={sectionCardStyle} extra={<Tag color="blue">实时概览</Tag>}>
              <Space direction="vertical" size={18} style={{ width: '100%' }}>
                <Card bordered={false} style={{ borderRadius: 14, background: '#f8fbff' }}>
                  <Statistic title="已完成任务" value={completedTasks} suffix={`/ ${totalTasks}`} />
                  <div style={{ marginTop: 16 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                      <Text type="secondary">总体完成度</Text>
                      <Text strong>{progressPercent}%</Text>
                    </div>
                    <Progress percent={progressPercent} strokeColor="#1677ff" trailColor="#eaf2ff" />
                  </div>
                </Card>

                <Card bordered={false} style={{ borderRadius: 14, background: '#fffaf0' }}>
                  <Space direction="vertical" size={8} style={{ width: '100%' }}>
                    <Text type="secondary">计划窗口</Text>
                    <Text strong>{project?.start_date || '-'} 至 {project?.end_date || '-'}</Text>
                    <Text type="secondary">待完成任务：{pendingTasks >= 0 ? pendingTasks : 0} 项</Text>
                  </Space>
                </Card>

                <div>
                  <Text strong style={{ display: 'block', marginBottom: 12 }}>任务时间轴</Text>
                  <Timeline
                    style={{ marginTop: 8, maxHeight: 560, overflowY: 'auto', paddingRight: 4 }}
                    items={tasks.map(t => ({
                      color: t.status === 'Completed' ? 'green' : 'blue',
                      key: t.id,
                      children: (
                        <div style={{ paddingBottom: 4 }}>
                          <Text strong>{t.name}</Text>
                          <div>
                            <Text type="secondary" style={{ fontSize: 12 }}>
                              {t.start_time ? new Date(t.start_time).toLocaleDateString() : '未设置时间'}
                            </Text>
                          </div>
                        </div>
                      )
                    }))}
                  />
                </div>
              </Space>
            </Card>
          </Col>
        </Row>
      </div>
    );
  };

  const renderWBS = () => (
    <Spin spinning={loading} tip="AI 正在生成 WBS...">
      <div>
        <div style={{ marginBottom: 16 }}>
          {currentUserRole !== UserRole.ENGINEER && (
              <Space>
            <Button type="primary" icon={<RobotOutlined />} onClick={handleGenerateWBS}>
                AI 自动生成任务分解表 (WBS)
            </Button>
            <Upload showUploadList={false} customRequest={handleUploadWBS}>
                <Button icon={<UploadOutlined />}>上传文件生成 WBS</Button>
            </Upload>
            <Button icon={<PlusOutlined />} onClick={() => openTaskModal()}>
                手动添加任务
            </Button>
          </Space>
          )}
        </div>
        <Table 
          dataSource={tasks} 
          rowKey="id"
          columns={[
            { title: '任务名称', dataIndex: 'name' },
            { 
              title: '负责人', 
              dataIndex: 'assignee_name', 
              render: (t, record) => (
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                  <span>
                    <UserOutlined /> {t || `未分配（提醒：${record.reminder_user_name || project?.manager_name || '未设置'}）`}
                  </span>
                  {(currentUserRole === UserRole.ADMIN || currentUserRole === UserRole.PROJECT_MANAGER) && (
                    <Button size="small" icon={<UserOutlined />} onClick={() => handleAssignTask(record)} />
                  )}
                </div>
              )
            },
            { title: '开始时间', dataIndex: 'start_time', render: (t) => t ? dayjs(t).format('YYYY-MM-DD HH:mm') : '-' },
            { title: '结束时间', dataIndex: 'end_time', render: (t) => t ? dayjs(t).format('YYYY-MM-DD HH:mm') : '-' },
            { title: '状态', dataIndex: 'status', render: (t) => <Tag color={t === 'Completed' ? 'green' : 'blue'}>{t}</Tag> },
            { title: '前置任务', dataIndex: 'predecessor_ids', render: (t) => t || '-' },
            {
                title: '操作',
                key: 'action',
                render: (_, record) => (currentUserRole !== UserRole.ENGINEER) && (
                    <Space>
                        <Button size="small" icon={<EditOutlined />} onClick={() => openTaskModal(record)} />
                        <Popconfirm title="确定删除任务?" onConfirm={() => handleDeleteTask(record.id)}>
                            <Button size="small" danger icon={<DeleteOutlined />} />
                        </Popconfirm>
                    </Space>
                )
            }
          ]} 
        />
      </div>
    </Spin>
  );

  const renderPersonnel = () => (
    <Spin spinning={loading} tip="AI 正在规划人员...">
      <div style={{ marginBottom: 16 }}>
        <Space>
            {currentUserRole !== UserRole.ENGINEER && (
                <>
                    <Button type="primary" icon={<RobotOutlined />} onClick={handleGeneratePersonnel}>
                    AI 辅助生成 (覆盖当前)
                    </Button>
                    <Button icon={<PlusOutlined />} onClick={() => openPersonnelModal()}>
                    手动添加岗位
                    </Button>
                </>
            )}
            <Button icon={<RobotOutlined />} onClick={handleGeneratePersonnelChart} disabled={personnel.length === 0}>
            AI 生成组织架构图
            </Button>
        </Space>
      </div>

      {personnelChart && (
          <Card 
            title="组织架构图" 
            variant="outlined"
            style={{ marginBottom: 16 }}
            extra={<Button type="link" onClick={() => setChartModalVisible(true)}>全屏查看</Button>}
          >
              <div style={{ textAlign: 'center', padding: '20px', background: '#fff' }}>
                  <MermaidChart chart={personnelChart} />
              </div>
          </Card>
      )}

      <Modal
        title="项目组织架构图"
        open={chartModalVisible}
        onCancel={() => setChartModalVisible(false)}
        footer={null}
        width="95%"
        style={{ top: 20 }}
        styles={{ body: { height: '85vh', overflow: 'auto', padding: '20px' } }}
      >       <div style={{ textAlign: 'center' }}>
             <MermaidChart chart={personnelChart} />
        </div>
      </Modal>
      
      <Table 
        dataSource={personnel}
        rowKey="id"
        pagination={false}
        columns={[
          { title: '岗位名称', dataIndex: 'role', key: 'role' },
          { title: '职责', dataIndex: 'responsibilities', key: 'responsibilities', width: '30%' },
          { title: '建议人数', dataIndex: 'count', key: 'count' },
          { 
              title: '实际负责人', 
              key: 'actual_user',
              width: '25%',
              render: (_, record) => (
                  <Select
                    mode="multiple"
                    style={{ width: '100%', minWidth: 200 }}
                    placeholder="选择负责人"
                    value={record.assigned_users?.map(u => u.id)}
                    onChange={(val) => handleAssignPersonnel(record.id, val)}
                    allowClear
                    disabled={currentUserRole === UserRole.ENGINEER}
                    optionFilterProp="children"
                  >
                      {users.map(u => (
                          <Option key={u.id} value={u.id}>{u.full_name} ({u.role})</Option>
                      ))}
                  </Select>
              )
          },
          {
            title: '操作',
            key: 'action',
            render: (_, record) => (currentUserRole !== UserRole.ENGINEER) && (
                <Space>
                    <Button size="small" icon={<EditOutlined />} onClick={() => openPersonnelModal(record)} />
                    <Popconfirm title="确定删除该岗位?" onConfirm={() => handleDeletePersonnel(record.id)}>
                        <Button size="small" danger icon={<DeleteOutlined />} />
                    </Popconfirm>
                </Space>
            )
          }
        ]}
      />
    </Spin>
  );

  const renderWorkflow = () => (
    <Spin spinning={loading} tip="AI 正在设计流程...">
      <div style={{ marginBottom: 16 }}>
        {currentUserRole !== UserRole.ENGINEER && (
            <Button type="primary" icon={<RobotOutlined />} onClick={handleGenerateWorkflow}>
            AI 生成前期手续办理流程
            </Button>
        )}
      </div>
      {workflow ? (
        <Card title="前期手续办理流程与建议">
          <div style={{ whiteSpace: 'pre-wrap', marginBottom: 16 }}>
             {workflow.description}
          </div>
          <Divider />
          <div style={{ overflowX: 'auto', padding: 16, background: 'white' }}>
             <MermaidChart chart={workflow.mermaid_code} />
          </div>
        </Card>
      ) : <p>暂无数据，请点击生成</p>}
    </Spin>
  );

  // Schedule Simulation State
  const [simulationTasks, setSimulationTasks] = useState<Task[]>([]);
  const [simulationAnalysis, setSimulationAnalysis] = useState("");
  const [simulating, setSimulating] = useState(false);

  useEffect(() => {
      if (activeTab === '3') {
          // Initialize simulation tasks with deep copy of current tasks when entering tab
          setSimulationTasks(JSON.parse(JSON.stringify(tasks)));
      }
  }, [activeTab, tasks]);

  const handleSimulateChange = (taskId: string, newStart: Date, newEnd: Date) => {
      // 1. Update the target task
      let updatedTasks = simulationTasks.map(t => {
          if (t.id.toString() === taskId) {
              return { ...t, start_time: newStart.toISOString(), end_time: newEnd.toISOString() };
          }
          return t;
      });

      // 2. Cascading Updates (Simplified CPM - Forward Pass)
      // Map task IDs to Task objects for easy access
      const taskMap = new Map<string, Task>();
      updatedTasks.forEach(t => taskMap.set(t.id.toString(), t));

      // Recursive function to update successors
      const updateSuccessors = (currentTaskId: string) => {
          const currentTask = taskMap.get(currentTaskId);
          if (!currentTask || !currentTask.end_time) return;

          const currentEnd = dayjs(currentTask.end_time);

          // Find direct successors (tasks that have currentTaskId in their predecessor_ids)
          updatedTasks.forEach(t => {
              if (t.predecessor_ids) {
                  const preds = t.predecessor_ids.split(',');
                  if (preds.includes(currentTaskId)) {
                      // Found a successor 't'
                      // Determine max end time of all its predecessors
                      let maxPredEnd = currentEnd;
                      
                      preds.forEach(predId => {
                          const p = taskMap.get(predId);
                          if (p && p.end_time) {
                              const pEnd = dayjs(p.end_time);
                              if (pEnd.isAfter(maxPredEnd)) {
                                  maxPredEnd = pEnd;
                              }
                          }
                      });

                      // New start date = maxPredEnd + 1 day (FS relationship)
                      const newSuccessorStart = maxPredEnd.add(1, 'day');
                      
                      // Calculate original duration to preserve it
                      const originalStart = dayjs(t.start_time);
                      const originalEnd = dayjs(t.end_time);
                      const duration = originalEnd.diff(originalStart, 'day');
                      
                      const newSuccessorEnd = newSuccessorStart.add(duration, 'day');

                      // Update if start date changed
                      if (!newSuccessorStart.isSame(originalStart, 'day')) {
                          t.start_time = newSuccessorStart.toISOString();
                          t.end_time = newSuccessorEnd.toISOString();
                          // Recursively update this task's successors
                          updateSuccessors(t.id.toString());
                      }
                  }
              }
          });
      };

      updateSuccessors(taskId);
      setSimulationTasks([...updatedTasks]);
  };

    // Fix maxPredEnd type
    const handleSimulatePredecessorChange = (taskId: string, newPreds: string[]) => {
      // 1. Update predecessors
      let updatedTasks = simulationTasks.map(t => {
          if (t.id.toString() === taskId) {
              return { ...t, predecessor_ids: newPreds.join(',') };
          }
          return t;
      });
      
      // 2. Trigger cascading updates for the modified task
      const targetTask = updatedTasks.find(t => t.id.toString() === taskId);
      if (targetTask) {
          let maxPredEnd: dayjs.Dayjs | null = null;
          newPreds.forEach(predId => {
              const p = updatedTasks.find(t => t.id.toString() === predId);
              if (p && p.end_time) {
                  const pEnd = dayjs(p.end_time);
                  if (!maxPredEnd || pEnd.isAfter(maxPredEnd)) {
                      maxPredEnd = pEnd;
                  }
              }
          });

          if (maxPredEnd) {
              const newStart = (maxPredEnd as dayjs.Dayjs).add(1, 'day');
              const originalStart = dayjs(targetTask.start_time);
              const originalEnd = dayjs(targetTask.end_time);
              const duration = originalEnd.diff(originalStart, 'day');
              
              targetTask.start_time = newStart.toISOString();
              targetTask.end_time = newStart.add(duration, 'day').toISOString();
          }
      }

      setSimulationTasks([...updatedTasks]);
      // 3. Trigger full cascade from this task
      // Note: Since we updated state locally, we might need a ref or effect, 
      // but for now, we can just call the logic. 
      // Actually handleSimulateChange does cascade. Let's extract the cascade logic.
      // For simplicity, I'll just rely on the user adjusting dates or implement a full recalc.
      // Re-using the cascade logic from handleSimulateChange requires the task map state.
      // Let's copy-paste the cascade logic or make it a function.
      
      // ... (Cascade logic similar to handleSimulateChange) ...
      // For this turn, let's just update the predecessors and let the user adjust dates if needed, 
      // OR better, implement a full auto-schedule function.
      
      // Let's do a full forward pass from the changed task
      const taskMap = new Map<string, Task>();
      updatedTasks.forEach(t => taskMap.set(t.id.toString(), t));
      
      const updateSuccessors = (currentTaskId: string) => {
          const currentTask = taskMap.get(currentTaskId);
          if (!currentTask || !currentTask.end_time) return;
          const currentEnd = dayjs(currentTask.end_time);

          updatedTasks.forEach(t => {
              if (t.predecessor_ids) {
                  const preds = t.predecessor_ids.split(',');
                  if (preds.includes(currentTaskId)) {
                      let maxPredEnd = dayjs(taskMap.get(preds[0])?.end_time || 0); 
                      // Re-eval all preds
                      preds.forEach(pid => {
                          const p = taskMap.get(pid);
                          if (p && p.end_time) {
                              const pEnd = dayjs(p.end_time);
                              if (pEnd.isAfter(maxPredEnd)) maxPredEnd = pEnd;
                          }
                      });
                      
                      const newStart = maxPredEnd.add(1, 'day');
                      const origStart = dayjs(t.start_time);
                      const duration = dayjs(t.end_time).diff(origStart, 'day');
                      
                      if (!newStart.isSame(origStart, 'day')) {
                          t.start_time = newStart.toISOString();
                          t.end_time = newStart.add(duration, 'day').toISOString();
                          updateSuccessors(t.id.toString());
                      }
                  }
              }
          });
      };
      
      updateSuccessors(taskId);
      setSimulationTasks([...updatedTasks]);
  };

  const handleAnalyzeSchedule = async () => {
      setSimulating(true);
      try {
          // Compare simulationTasks with original tasks to find adjustments
          const adjustments = simulationTasks.map(st => {
              const ot = tasks.find(t => t.id === st.id);
              if (!ot) return null;
              
              const startDiff = dayjs(st.start_time).diff(dayjs(ot.start_time), 'day');
              const endDiff = dayjs(st.end_time).diff(dayjs(ot.end_time), 'day');
              
              if (startDiff !== 0 || endDiff !== 0) {
                  return {
                      name: st.name,
                      originalStart: ot.start_time,
                      originalEnd: ot.end_time,
                      newStart: st.start_time,
                      newEnd: st.end_time,
                      status: st.status,
                      impact: endDiff > 0 ? `Delayed by ${endDiff} days` : (endDiff < 0 ? `Early by ${Math.abs(endDiff)} days` : 'On Time')
                  };
              }
              return null;
          }).filter(Boolean);

          const payload = {
              baseline: tasks.map(t => ({ name: t.name, start: t.start_time, end: t.end_time })),
              adjustments: adjustments,
              simulated_schedule: simulationTasks.map(t => ({ name: t.name, start: t.start_time, end: t.end_time }))
          };

          const res = await client.post(`/projects/${id}/analyze-schedule`, payload);
          setSimulationAnalysis(res.data.analysis);
          message.success("AI 分析完成");
      } catch (err) {
          console.error(err);
          message.error("分析失败");
      } finally {
          setSimulating(false);
      }
  };

  const renderCharts = () => (
    <div style={{ paddingBottom: 40 }}>
        {/* Progress Stats */}
        {progressStats && (
            <Row gutter={16} style={{ marginBottom: 24 }}>
                <Col span={6}>
                    <Statistic title="任务总数" value={progressStats.total} prefix={<FileOutlined />} />
                </Col>
                <Col span={6}>
                    <Statistic title="提前完成" value={progressStats.early} valueStyle={{ color: '#52c41a' }} />
                </Col>
                <Col span={6}>
                    <Statistic title="按期完成" value={progressStats.on_time} valueStyle={{ color: '#1890ff' }} />
                </Col>
                <Col span={6}>
                    <Statistic title="滞后完成" value={progressStats.delayed} valueStyle={{ color: '#f5222d' }} />
                </Col>
            </Row>
        )}

        <Card title="项目实际进度监控 (实际执行情况)" style={{ marginBottom: 24 }}>
            <Alert message="此处反映项目实际执行进度，依据任务完成确认时间生成，作为项目后评价依据。" type="info" showIcon style={{ marginBottom: 16 }} />
            {ganttTasks.length > 0 ? (
                <CustomGantt tasks={ganttTasks} onTaskClick={handleTaskClick} />
            ) : <p>暂无任务数据，请先生成 WBS</p>}
        </Card>

        <Card title="进度调整与模拟 (风险预控工具)" extra={<Button type="primary" icon={<BulbOutlined />} onClick={handleAnalyzeSchedule} loading={simulating}>AI 进度偏差分析与建议</Button>}>
            <Alert title="在此处调整任务时间以模拟进度影响（不影响实际项目计划），点击上方AI按钮获取专业建议。" type="warning" showIcon style={{ marginBottom: 16 }} />
            
            {simulationAnalysis && (
                <Alert
                    message="AI 分析报告"
                    description={<div style={{ whiteSpace: 'pre-wrap' }}>{simulationAnalysis}</div>}
                    type="success"
                    showIcon
                    style={{ marginBottom: 16 }}
                    closable
                    onClose={() => setSimulationAnalysis("")}
                />
            )}

            <div style={{ height: 500, overflow: 'auto' }}>
                <Table
                    dataSource={simulationTasks}
                    rowKey="id"
                    pagination={false}
                    size="small"
                    columns={[
                        { title: '任务名称', dataIndex: 'name', width: 200 },
                        { 
                            title: '模拟开始时间', 
                            dataIndex: 'start_time',
                            width: 200,
                            render: (t, record) => (
                                <DatePicker 
                                    allowClear={false}
                                    value={t ? dayjs(t) : null} 
                                    onChange={(date) => {
                                        if (date && record.end_time) {
                                            handleSimulateChange(record.id.toString(), date.toDate(), new Date(record.end_time));
                                        }
                                    }}
                                />
                            )
                        },
                        { 
                            title: '模拟完成时间', 
                            dataIndex: 'end_time',
                            width: 200,
                            render: (t, record) => (
                                <DatePicker 
                                    allowClear={false}
                                    value={t ? dayjs(t) : null} 
                                    onChange={(date) => {
                                        if (date && record.start_time) {
                                            handleSimulateChange(record.id.toString(), new Date(record.start_time), date.toDate());
                                        }
                                    }}
                                />
                            )
                        },
                        { 
                            title: '工期 (天)', 
                            key: 'duration',
                            render: (_, record) => {
                                if (record.start_time && record.end_time) {
                                    const diff = dayjs(record.end_time).diff(dayjs(record.start_time), 'day');
                                    return diff >= 0 ? diff + 1 : 0;
                                }
                                return '-';
                            }
                        },
                        {
                            title: '前置任务',
                            dataIndex: 'predecessor_ids',
                            width: 200,
                            render: (t, record) => (
                                <Select
                                    mode="multiple"
                                    style={{ width: '100%' }}
                                    placeholder="无"
                                    value={t ? t.split(',') : []}
                                    onChange={(vals) => handleSimulatePredecessorChange(record.id.toString(), vals)}
                                >
                                    {simulationTasks.filter(task => task.id !== record.id).map(task => (
                                        <Option key={task.id} value={task.id.toString()}>{task.name}</Option>
                                    ))}
                                </Select>
                            )
                        }
                    ]}
                />
                <div style={{ marginTop: 16 }}>
                    <h4>模拟甘特图预览 (绿色: 提前/按期, 红色: 滞后)</h4>
                    <CustomGantt 
                        tasks={simulationTasks.filter(t => t.start_time && t.end_time).map(t => {
                            const originalTask = tasks.find(ot => ot.id === t.id);
                            const planStart = originalTask && originalTask.start_time ? new Date(originalTask.start_time) : new Date(t.start_time!);
                            const planEnd = originalTask && originalTask.end_time ? new Date(originalTask.end_time) : new Date(t.end_time!);
                            
                            return {
                                id: `sim-${t.id}`,
                                name: t.name,
                                start: planStart,
                                end: planEnd,
                                actualStart: new Date(t.start_time!),
                                actualEnd: new Date(t.end_time!),
                                progress: t.status === 'Completed' ? 100 : 0,
                            };
                        })} 
                    />
                </div>
            </div>
        </Card>
    </div>
  );

  const renderLogs = () => {
    // Group logs by user
    const userLogMap: {[key: string]: WorkLog[]} = {};
    const userHoursMap: {[key: string]: number} = {};
    let totalProjectHours = 0;

    // Filter to only Saved logs for the library view
    const savedLogs = logs.filter(l => l.status === 'Saved');

    savedLogs.forEach(log => {
        if (!userLogMap[log.user_name]) {
            userLogMap[log.user_name] = [];
            userHoursMap[log.user_name] = 0;
        }
        userLogMap[log.user_name].push(log);
        userHoursMap[log.user_name] += (log.hours || 0);
        totalProjectHours += (log.hours || 0);
    });

    const [selectedUser, setSelectedUser] = useState<string | null>(null);

    // Filter logs for list
    const filteredLogs = selectedUser 
        ? (userLogMap[selectedUser] || []) 
        : savedLogs;

    return (
    <div style={{ padding: 16 }}>
        {/* Stats Summary */}
        <Row gutter={16} style={{ marginBottom: 24 }}>
            <Col span={8}>
                <Statistic title="项目累计总工时" value={totalProjectHours} suffix="小时" prefix={<ClockCircleOutlined />} />
            </Col>
            <Col span={8}>
                <Statistic title="参与人员总数" value={Object.keys(userLogMap).length} prefix={<TeamOutlined />} />
            </Col>
            <Col span={8}>
                <Statistic title="累计日志条数" value={savedLogs.length} prefix={<FileTextOutlined />} />
            </Col>
        </Row>

        <Row gutter={24}>
            {/* Left: Personnel List */}
            <Col span={6}>
                <Card title="项目参与人员" size="small">
                    <List
                        dataSource={Object.keys(userLogMap)}
                        renderItem={userName => {
                            const userHours = userHoursMap[userName];
                            return (
                                <List.Item 
                                    style={{ 
                                        cursor: 'pointer', 
                                        backgroundColor: selectedUser === userName ? '#e6f7ff' : 'transparent',
                                        padding: '8px'
                                    }}
                                    onClick={() => setSelectedUser(userName === selectedUser ? null : userName)}
                                >
                                    <List.Item.Meta
                                        avatar={<Avatar style={{ backgroundColor: '#87d068' }}>{userName[0]}</Avatar>}
                                        title={userName}
                                        description={`累计工时: ${userHours}h`}
                                    />
                                </List.Item>
                            );
                        }}
                    />
                </Card>
            </Col>

            {/* Right: Log History & Action */}
            <Col span={18}>
                <Card 
                    title={selectedUser ? `${selectedUser} 的日志记录` : "所有日志记录 (已归档)"} 
                >
                    <Table
                        dataSource={filteredLogs}
                        rowKey="id"
                        pagination={{ pageSize: 10 }}
                        columns={[
                            { title: '日期', dataIndex: 'log_date', render: d => dayjs(d).format('YYYY-MM-DD') },
                            { title: '姓名', dataIndex: 'user_name' },
                            { title: '工时', dataIndex: 'hours', render: h => `${h}h` },
                            { title: '内容', dataIndex: 'content', width: '40%' },
                            { title: '评分', dataIndex: 'score', render: s => <Tag color={s>=80?'green':s>=60?'orange':'red'}>{s}</Tag> },
                            { 
                                title: '状态', 
                                dataIndex: 'status', 
                                render: (s, record) => {
                                    if (s === 'Returned') return <Tag color="red" title={record.rejection_reason}>已退回</Tag>;
                                    if (s === 'Saved') return <Tag color="green">已归档</Tag>;
                                    return <Tag color="blue">已提交</Tag>;
                                }
                            },
                            {
                                title: '操作',
                                render: (_, record) => (
                                    <Space>
                                        <Button type="link" size="small" onClick={() => {
                                             Modal.info({
                                                 title: '日志详情',
                                                 content: (
                                                     <div>
                                                         <p><b>日期:</b> {dayjs(record.log_date).format('YYYY-MM-DD')}</p>
                                                         <p><b>内容:</b> {record.content}</p>
                                                         <p><b>AI点评:</b> {record.feedback}</p>
                                                         {record.rejection_reason && <p style={{color:'red'}}><b>退回原因:</b> {record.rejection_reason}</p>}
                                                     </div>
                                                 )
                                             });
                                        }}>查看</Button>
                                    </Space>
                                )
                            }
                        ]}
                    />
                </Card>
            </Col>
        </Row>

        <Modal
            title="填报工作日志"
            open={logFormVisible}
            onCancel={() => setLogFormVisible(false)}
            footer={null}
        >
             <Form form={logForm} layout="vertical" onFinish={(vals) => { handleAddLog(vals); setLogFormVisible(false); }}>
                <Form.Item name="log_date" label="日期" rules={[{ required: true }]} initialValue={dayjs()}>
                  <DatePicker style={{ width: '100%' }} />
                </Form.Item>
                <Form.Item name="content" label="工作内容" rules={[{ required: true }]}>
                  <Input.TextArea rows={6} placeholder="简要记录今日工作..." />
                </Form.Item>
                <div style={{ marginBottom: 16 }}>
                  <Button icon={<RobotOutlined />} onClick={handleLogAssist} loading={loading} style={{ marginRight: 8 }}>
                    AI 辅助润色
                  </Button>
                  <Button type="primary" htmlType="submit">
                    提交存档
                  </Button>
                </div>
              </Form>
        </Modal>
    </div>
    );
  };

  const handleSelectCandidate = (userId: number) => {
      // Find selected personnel item and update it
      if (selectedPersonnel) {
          message.success("Candidate Selected (Mock)");
          setRecommendModalVisible(false);
      }
  };

  return (
    <div style={pageStyle}>
      <Card style={{ ...panelCardStyle, marginBottom: 16 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
          <div>
            <Title level={3} style={{ margin: 0 }}>项目管理</Title>
            <Text type="secondary">统一项目详情页当前可见主区域样式，保持与工作台、风险库、项目列表一致。</Text>
          </div>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/')}>
            返回列表
          </Button>
        </div>
      </Card>
      
      <Card style={panelCardStyle} bodyStyle={{ padding: 20 }}>
        <Tabs 
          activeKey={activeTab} 
          onChange={setActiveTab}
          type="card"
          items={[
          { key: '1', label: '项目概览', children: renderOverview() },
          { key: '2', label: '任务分解 (WBS)', children: renderWBS() },
          { key: '3', label: '进度图表', children: renderCharts() },
          { key: '4', label: '人员分工', children: renderPersonnel() },
          { key: '5', label: '流程图', children: renderWorkflow() },
          { key: '6', label: '日志库', children: renderLogs() },
          {
            key: '7',
            label: '成本测算',
            children: (
                <CostEstimation 
                    projectId={parseInt(id!)} 
                    totalInvestment={project?.investment_scale || 0} 
                />
            )
          },
          {
            key: '8',
            label: '合同管理',
            children: (
                <ContractManager 
                    projectId={parseInt(id!)} 
                    readOnly={currentUserRole === UserRole.ENGINEER}
                />
            )
          }
        ]}
        />
      </Card>
 
      <Modal
title="确认任务完成"
        open={completionModalVisible}
        onOk={confirmCompletion}
        onCancel={() => setCompletionModalVisible(false)}
        footer={[
            <Button key="cancel" onClick={() => setCompletionModalVisible(false)}>
                取消
            </Button>,
            <Button key="today" onClick={() => setCompletionDate(dayjs())}>
                今日
            </Button>,
            <Button key="submit" type="primary" onClick={confirmCompletion}>
                确定
            </Button>,
        ]}
      >
          <p>请确认任务实际完成日期：</p>
          <DatePicker 
            value={completionDate} 
            onChange={setCompletionDate} 
            style={{ width: '100%' }} 
            showTime 
          />
      </Modal>

      <Modal
        title="分配任务负责人"
        open={assignModalVisible}
        onOk={submitAssignTask}
        onCancel={() => setAssignModalVisible(false)}
      >
        <p>将任务 <b>{selectedTask?.name}</b> 分配给已在本项目人员分工中的成员：</p>
        {projectAssignmentUsers.length === 0 && (
          <Alert
            type="warning"
            showIcon
            message="请先完成项目人员分工"
            description={`当前项目尚未分配可选人员。任务不指定负责人时，将提醒项目经理：${project?.manager_name || '未设置'}`}
            style={{ marginBottom: 12 }}
          />
        )}
        <Select
          style={{ width: '100%' }}
          placeholder="选择已分配到本项目的成员"
          value={selectedUserId}
          onChange={setSelectedUserId}
        >
          <Option value={null}>不指定负责人（提醒项目经理）</Option>
          {projectAssignmentUsers.map(u => (
            <Option key={u.id} value={u.id}>{u.full_name}{u.department ? `（${u.department}）` : ''}</Option>
          ))}
        </Select>
      </Modal>

      <Modal
        title={selectedTask ? "编辑任务" : "新增任务"}
        open={taskModalVisible}
        onOk={() => taskForm.submit()}
        onCancel={() => setTaskModalVisible(false)}
      >
          <Form form={taskForm} onFinish={handleCreateOrUpdateTask} layout="vertical">
              <Form.Item name="name" label="任务名称" rules={[{ required: true }]}>
                  <Input />
              </Form.Item>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
                <Form.Item name="start_time" label="开始时间">
                    <DatePicker showTime={{ format: 'HH:mm' }} format="YYYY-MM-DD HH:mm" style={{ width: '100%' }} />
                </Form.Item>
                <Form.Item name="end_time" label="结束时间">
                    <DatePicker showTime={{ format: 'HH:mm' }} format="YYYY-MM-DD HH:mm" style={{ width: '100%' }} />
                </Form.Item>
              </div>
              <Form.Item
                name="assignee_id"
                label="任务负责人"
                extra="只可选择已加入本项目人员分工的成员；不指定时，日程提醒将发送给项目经理。"
              >
                <Select
                  allowClear
                  placeholder={projectAssignmentUsers.length ? '选择项目成员' : '请先在人员分工中加入成员'}
                  disabled={projectAssignmentUsers.length === 0}
                >
                  {projectAssignmentUsers.map(user => (
                    <Option key={user.id} value={user.id}>
                      {user.full_name}{user.department ? `（${user.department}）` : ''}
                    </Option>
                  ))}
                </Select>
              </Form.Item>
              {projectAssignmentUsers.length === 0 && (
                <Alert
                  type="warning"
                  showIcon
                  message="暂无可指派成员"
                  description={`请先在“人员分工”中设置项目成员；当前未分配的WBS任务将由项目经理${project?.manager_name ? `“${project.manager_name}”` : ''}接收提醒。`}
                  style={{ marginBottom: 16 }}
                />
              )}
              <Form.Item name="predecessor_ids" label="前置任务">
                  <Select mode="multiple" placeholder="选择前置任务">
                      {tasks.filter(t => t.id !== selectedTask?.id).map(t => (
                          <Option key={t.id} value={t.id.toString()}>{t.name}</Option>
                      ))}
                  </Select>
              </Form.Item>
          </Form>
      </Modal>

      <Modal
        title="添加参建单位"
        open={unitModalVisible}
        onOk={() => unitForm.submit()}
        onCancel={() => setUnitModalVisible(false)}
      >
          <Form form={unitForm} onFinish={handleAddUnit} layout="vertical">
              <Form.Item name="name" label="单位名称" rules={[{ required: true }]}>
                  <Input />
              </Form.Item>
              <Form.Item name="service_content" label="服务内容">
                  <Input.TextArea />
              </Form.Item>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px' }}>
                  <Form.Item name="contact_person" label="联系人">
                      <Input />
                  </Form.Item>
                  <Form.Item name="contact_info" label="联系方式">
                      <Input />
                  </Form.Item>
              </div>
              <Form.Item name="contract_file_path" label="合同文件">
                   <Space.Compact style={{ width: '100%' }}>
                     <Form.Item name="contract_file_path" noStyle>
                         <Input style={{ width: 'calc(100% - 100px)' }} readOnly placeholder="请上传文件" />
                     </Form.Item>
                     <Upload 
                         customRequest={(options) => handleFileUpload(options, (path) => unitForm.setFieldsValue({ contract_file_path: path }))} 
                         showUploadList={false}
                     >
                         <Button icon={<UploadOutlined />}>上传</Button>
                     </Upload>
                 </Space.Compact>
              </Form.Item>
          </Form>
      </Modal>
      <Modal
        title={selectedPersonnel ? "编辑岗位" : "新增岗位"}
        open={personnelModalVisible}
        onOk={() => personnelForm.submit()}
        onCancel={() => setPersonnelModalVisible(false)}
      >
          <Form form={personnelForm} onFinish={handleAddOrUpdatePersonnel} layout="vertical">
              <Form.Item name="role" label="岗位名称" rules={[{ required: true }]}>
                  <Input />
              </Form.Item>
              <Form.Item name="responsibilities" label="职责与主要工作内容" rules={[{ required: true }]}>
                  <Input.TextArea rows={4} />
              </Form.Item>
              <Form.Item name="count" label="建议人数" initialValue={1}>
                  <Input type="number" />
              </Form.Item>
          </Form>
      </Modal>

      <Modal
        title="人员智能推荐 (AI)"
        open={recommendModalVisible}
        onCancel={() => setRecommendModalVisible(false)}
        footer={null}
        width={800}
      >
          <Table
            dataSource={recommendations}
            rowKey={(r) => r.user.id}
            columns={[
                { title: '姓名', dataIndex: ['user', 'full_name'], key: 'name' },
                { title: '职称/岗位', dataIndex: ['user', 'title'], key: 'title', render: (t, r) => `${t || '-'} / ${r.user.role}` },
                { title: '匹配度', dataIndex: 'score', key: 'score', render: (val) => <span style={{ color: val > 80 ? 'green' : 'orange', fontWeight: 'bold' }}>{val} 分</span> },
                { title: '当前负责项目', dataIndex: 'workload', key: 'workload', render: (val) => <Tag color={val > 2 ? 'red' : 'green'}>{val} 个</Tag> },
                { title: '推荐理由', dataIndex: 'reason', key: 'reason', width: '30%' },
                {
                    title: '操作',
                    key: 'action',
                    render: (_, record) => (
                        <Button type="primary" size="small" onClick={() => handleSelectCandidate(record.user.id)}>
                            选择
                        </Button>
                    )
                }
            ]}
          />
      </Modal>

    </div>
  );
};

export default ProjectDetail;
