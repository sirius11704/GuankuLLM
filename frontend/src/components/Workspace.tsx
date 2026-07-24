import React, { useState, useMemo, useEffect } from 'react';
import {
  Row, Col, Card, Calendar, Badge, List, Typography, Tag,
  Button, Space, Timeline, Statistic, Grid, Avatar,
  Segmented, Switch, Tooltip, Modal, Spin, Dropdown, Collapse, Drawer,
} from 'antd';
import {
  CalendarOutlined, ClockCircleOutlined, ProjectOutlined,
  FileTextOutlined, TeamOutlined, BellOutlined, CheckCircleOutlined,
  PlusOutlined, ScheduleOutlined, RightOutlined, FireOutlined,
  EnvironmentOutlined, WarningFilled, RobotOutlined,
} from '@ant-design/icons';
import dayjs, { Dayjs } from 'dayjs';
import type { CalendarProps } from 'antd';
import client from '../api/client';
import { useUser, UserRole } from '../context/UserContext';
import type { ScheduleItem, LogBadgeStatus, WorkspaceStats, WbsTasksResponse, WbsTaskItem } from '../types';
import ScheduleModal from './ScheduleModal';
import UnifiedDailyLogModal, { type DailyLogMode } from './UnifiedDailyLogModal';
import DailyLogLibraryModal from './DailyLogLibraryModal';

const { Title, Text } = Typography;
const { useBreakpoint } = Grid;

// ─── 模拟日程数据 ───
interface CalendarEvent {
  date: string;
  type: 'milestone' | 'meeting' | 'deadline' | 'review' | 'task';
  title: string;
  project: string;
  time?: string;
  source?: string;
}

interface TeamScheduleDateGroup {
  date: string;
  schedules: ScheduleItem[];
  creators: Array<{ name: string; schedules: ScheduleItem[] }>;
}

const MOCK_EVENTS: CalendarEvent[] = [
  { date: '2026-06-23', type: 'meeting', title: '大兴机场配套项目周例会', project: '北京大兴国际机场配套咨询' },
  { date: '2026-06-23', type: 'review', title: '临港新片区方案评审', project: '上海临港新片区综合咨询' },
  { date: '2026-06-24', type: 'milestone', title: '轨道交通19号线结构封顶验收', project: '北京城市轨道交通19号线监理' },
  { date: '2026-06-24', type: 'task', title: '提交月度安全检查报告', project: '天津滨海新区智慧城市监理' },
  { date: '2026-06-25', type: 'meeting', title: '前海自贸区设计协调会', project: '深圳前海自贸区监理' },
  { date: '2026-06-25', type: 'deadline', title: '科学城地下空间BIM交付', project: '武汉光谷科学岛咨询' },
  { date: '2026-06-26', type: 'review', title: '首都机场扩建专项验收', project: '北京大兴国际机场配套咨询' },
  { date: '2026-06-26', type: 'meeting', title: '丝路科学城投资决策会', project: '西安高新区丝路科学城监理' },
  { date: '2026-06-27', type: 'milestone', title: '生物城一期工程竣工节点', project: '成都天府国际生物城监理' },
  { date: '2026-06-27', type: 'meeting', title: '虹桥枢纽国际方案评审', project: '上海虹桥国际开放枢纽咨询' },
  { date: '2026-06-28', type: 'task', title: '季度工程保险续保', project: '北京工人体育场改造复建咨询' },
  { date: '2026-06-28', type: 'deadline', title: '国贸CBD监理总结报告', project: '北京国贸CBD核心区监理' },
  { date: '2026-06-30', type: 'milestone', title: '白云机场三期初步设计', project: '广州白云机场三期咨询' },
  { date: '2026-07-01', type: 'meeting', title: '副中心交通枢纽监理例会', project: '北京城市副中心交通枢纽监理' },
  { date: '2026-07-02', type: 'deadline', title: '氢能示范区可行性研究', project: '北京大兴氢能示范区咨询' },
  { date: '2026-07-03', type: 'milestone', title: '上合示范区施工图审查', project: '青岛上合示范区监理' },
  { date: '2026-07-05', type: 'review', title: '科学城监理中期评审', project: '合肥综合性科学中心监理' },
  { date: '2026-07-07', type: 'meeting', title: '太湖新城阶段性成果汇报', project: '无锡太湖新城咨询' },
  { date: '2026-07-08', type: 'milestone', title: '金州湾机场初步设计交付', project: '大连金州湾国际机场咨询' },
  { date: '2026-07-10', type: 'deadline', title: 'T3B航站楼监理月报', project: '重庆江北国际机场T3B咨询' },
  { date: '2026-07-12', type: 'meeting', title: '松山湖科学城项目启动会', project: '东莞松山湖科学城咨询' },
  { date: '2026-07-15', type: 'milestone', title: '生物医药基地二期验收', project: '北京亦庄生物医药基地监理' },
  { date: '2026-07-15', type: 'review', title: '南京地下空间安全评审', project: '南京江北新区地下空间监理' },
];

const EVENT_TYPE_CONFIG: Record<string, { label: string; color: string; bg: string }> = {
  milestone: { label: '里程碑', color: '#7c3aed', bg: 'rgba(124,58,237,0.12)' },
  meeting: { label: '会议', color: '#00d4ff', bg: 'rgba(0,212,255,0.12)' },
  deadline: { label: '截止日', color: '#ef4444', bg: 'rgba(239,68,68,0.12)' },
  review: { label: '评审', color: '#f59e0b', bg: 'rgba(245,158,11,0.12)' },
  task: { label: '任务', color: '#10b981', bg: 'rgba(16,185,129,0.12)' },
};

// ─── 模拟待办 ───
interface TodoItem {
  id: number;
  title: string;
  project: string;
  priority: 'high' | 'medium' | 'low';
  due: string;
  done: boolean;
}

const MOCK_TODOS: TodoItem[] = [
  { id: 1, title: '审核大兴机场三期监理方案', project: '北京大兴国际机场配套咨询', priority: 'high', due: '2026-06-23', done: false },
  { id: 2, title: '提交临港片区环评补充材料', project: '上海临港新片区综合咨询', priority: 'high', due: '2026-06-24', done: false },
  { id: 3, title: '确认前海自贸区BIM模型版本', project: '深圳前海自贸区监理', priority: 'medium', due: '2026-06-25', done: false },
  { id: 4, title: '更新生物城监理日志', project: '成都天府国际生物城监理', priority: 'medium', due: '2026-06-25', done: false },
  { id: 5, title: '签署副中心枢纽监理变更单', project: '北京城市副中心交通枢纽监理', priority: 'high', due: '2026-06-26', done: false },
  { id: 6, title: '完成国际合作区规划建议', project: '天津国家会展中心咨询', priority: 'low', due: '2026-06-27', done: true },
  { id: 7, title: '反馈丝路科学城景观方案', project: '西安高新区丝路科学城监理', priority: 'low', due: '2026-06-28', done: true },
  { id: 8, title: '复核上合示范区结构计算书', project: '青岛上合示范区监理', priority: 'medium', due: '2026-06-30', done: false },
];

// ─── 近期动态 ───
const MOCK_ACTIVITIES = [
  { time: '10分钟前', action: '提交了', target: '大兴机场监理周报', user: '张工', project: '北京大兴国际机场配套咨询', color: '#00d4ff' },
  { time: '32分钟前', action: '更新了', target: '临港片区施工进度', user: '李工', project: '上海临港新片区综合咨询', color: '#10b981' },
  { time: '1小时前', action: '完成了', target: '前海BIM模型审核', user: '王工', project: '深圳前海自贸区监理', color: '#10b981' },
  { time: '2小时前', action: '创建了', target: '生物城监理新任务', user: '赵工', project: '成都天府国际生物城监理', color: '#7c3aed' },
  { time: '3小时前', action: '评论了', target: '副中心枢纽设计变更', user: '钱工', project: '北京城市副中心交通枢纽监理', color: '#f59e0b' },
  { time: '5小时前', action: '上传了', target: '科学城环评报告', user: '孙工', project: '合肥综合性科学中心监理', color: '#06b6d4' },
];

const Workspace: React.FC = () => {
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const { currentUserRole, user } = useUser();
  const isAdmin = currentUserRole === UserRole.ADMIN
    || currentUserRole === UserRole.COMPANY_LEADER
    || currentUserRole === UserRole.PROJECT_MANAGER;
  const canViewTeamAgenda = currentUserRole === UserRole.ADMIN
    || currentUserRole === UserRole.COMPANY_LEADER;

  const [selectedDate, setSelectedDate] = useState<Dayjs>(dayjs());
  const [viewMode, setViewMode] = useState<string>('calendar');
  const [useMock, setUseMock] = useState(false);
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
  const [dailyLogMode, setDailyLogMode] = useState<DailyLogMode | null>(null);
  const [dailyLogLibraryOpen, setDailyLogLibraryOpen] = useState(false);
  const [realSchedules, setRealSchedules] = useState<ScheduleItem[]>([]);
  const [teamSchedules, setTeamSchedules] = useState<ScheduleItem[]>([]);
  const [teamAgendaOpen, setTeamAgendaOpen] = useState(false);
  const [teamAgendaLoading, setTeamAgendaLoading] = useState(false);
  const [teamAgendaHasMore, setTeamAgendaHasMore] = useState(false);
  const [recentSchedules, setRecentSchedules] = useState<ScheduleItem[]>([]);
  const [logBadge, setLogBadge] = useState<LogBadgeStatus>({ has_written_today: true, pending_count: 0, today: '' });
  const [workspaceStats, setWorkspaceStats] = useState<WorkspaceStats | null>(null);
  const [wbsTasks, setWbsTasks] = useState<WbsTaskItem[]>([]);
  const [allTodosModalOpen, setAllTodosModalOpen] = useState(false);
  const [suggestionModalOpen, setSuggestionModalOpen] = useState(false);
  const [suggestionLoading, setSuggestionLoading] = useState(false);
  const [suggestionData, setSuggestionData] = useState<{advice: string; files: any[]} | null>(null);
  const [suggestionTodoTitle, setSuggestionTodoTitle] = useState('');

  // 获取真实数据
  useEffect(() => {
    if (!useMock) {
      if (!canViewTeamAgenda || user?.id) {
        client.get<ScheduleItem[]>('/schedules/').then(r => {
          const schedules = r.data || [];
          setRealSchedules(canViewTeamAgenda
            ? schedules.filter(schedule => schedule.creator_id === user?.id)
            : schedules);
        }).catch(() => {});
      }
      client.get<ScheduleItem[]>('/schedules/recent-activity').then(r => setRecentSchedules(r.data || [])).catch(() => {});
      client.get<LogBadgeStatus>('/schedules/badge-check').then(r => setLogBadge(r.data)).catch(() => {});
      client.get<WorkspaceStats>('/dashboard/workspace-stats').then(r => setWorkspaceStats(r.data)).catch(() => {});
      client.get<WbsTasksResponse>('/schedules/calendar-wbs').then(r => setWbsTasks(r.data?.tasks || [])).catch(() => {});
    }
  }, [useMock, scheduleModalOpen, dailyLogMode, dailyLogLibraryOpen, canViewTeamAgenda, user?.id]);

  useEffect(() => {
    if (useMock || !canViewTeamAgenda || !user?.id) {
      setTeamSchedules([]);
      setTeamAgendaHasMore(false);
      return;
    }
    setTeamAgendaLoading(true);
    client.get<ScheduleItem[]>('/schedules/team-agenda', {
      params: { days_before: 30, days_after: 90, limit: 100, offset: 0 },
    }).then(r => {
      const schedules = r.data || [];
      setTeamSchedules(schedules);
      setTeamAgendaHasMore(schedules.length === 100);
    }).catch(() => {
      setTeamSchedules([]);
      setTeamAgendaHasMore(false);
    }).finally(() => setTeamAgendaLoading(false));
  }, [useMock, canViewTeamAgenda, user?.id, scheduleModalOpen]);

  const loadMoreTeamSchedules = async () => {
    if (teamAgendaLoading || !teamAgendaHasMore) return;
    setTeamAgendaLoading(true);
    try {
      const response = await client.get<ScheduleItem[]>('/schedules/team-agenda', {
        params: { days_before: 30, days_after: 90, limit: 100, offset: teamSchedules.length },
      });
      const schedules = response.data || [];
      setTeamSchedules(previous => [...previous, ...schedules]);
      setTeamAgendaHasMore(schedules.length === 100);
    } catch {
      setTeamAgendaHasMore(false);
    } finally {
      setTeamAgendaLoading(false);
    }
  };

  const showBadge = !logBadge.has_written_today;

  // 动态统计值
  const activeProjectCount = useMemo(() =>
    !useMock && workspaceStats ? workspaceStats.active_project_count : 28,
  [useMock, workspaceStats]);
  const teamOnline = useMemo(() =>
    !useMock && workspaceStats ? workspaceStats.team_online : 42,
  [useMock, workspaceStats]);

  // 动态活动
  const displayActivities = useMemo(() => {
    if (useMock) return MOCK_ACTIVITIES;
    return recentSchedules.map(schedule => ({
      time: dayjs(schedule.created_at).format('M月D日 HH:mm'),
      action: '新建日程',
      target: schedule.name,
      user: schedule.creator_name || '系统用户',
      project: schedule.project_name || '个人日程',
      color: schedule.type === 'project' ? '#7c3aed' : '#00d4ff',
    }));
  }, [useMock, recentSchedules]);

  // 待办：模拟用 MOCK_TODOS，真实用 WBS 任务
  const todoItems = useMemo(() => {
    if (useMock) return MOCK_TODOS;
    // 真实模式：从 WBS 任务生成待办
    return wbsTasks.filter(t => !t.is_completed && t.status !== 'Completed').map(t => ({
      id: t.id,
      title: t.name,
      project: t.project_name,
      priority: (t.status === 'Pending' ? 'high' : 'medium') as 'high' | 'medium' | 'low',
      due: t.end_time ? t.end_time.split('T')[0] : '',
      done: false,
    }));
  }, [useMock, wbsTasks]);

  const todayTodos = useMemo(() => todoItems.filter(t => !t.done).slice(0, 5), [todoItems]);
  const highPriorityCount = useMemo(() => todoItems.filter(t => !t.done && t.priority === 'high').length, [todoItems]);

  // ─── 执行建议 ───
  const handleTaskSuggestion = async (item: {id: number; title: string; project: string; priority: string; due: string; done: boolean}) => {
    setSuggestionTodoTitle(item.title);
    setSuggestionModalOpen(true);
    setSuggestionLoading(true);
    setSuggestionData(null);
    if (!useMock) {
      try {
        const r = await client.post('/dashboard/task-suggestion', { task_id: item.id });
        const adviceText = typeof r.data?.advice === 'string'
          ? r.data.advice
          : r.data?.advice?.execution_advice || JSON.stringify(r.data?.advice || {}, null, 2);
        setSuggestionData({ advice: adviceText, files: r.data?.related_files || [] });
      } catch {
        setSuggestionData({
          advice: `【${item.title}】\n\n执行建议（AI Agent 生成）：\n\n1. 分析任务需求和关键节点，明确各阶段交付物的质量标准\n2. 协调相关团队资源，确保人员配置满足任务需求\n3. 建立进度跟踪机制，每周进行进度评审和调整\n4. 识别潜在风险点，提前制定应对预案\n5. 在任务完成后进行复盘总结，沉淀经验教训`,
          files: [],
        });
      } finally {
        setSuggestionLoading(false);
      }
    } else {
      setTimeout(() => {
        setSuggestionData({
          advice: `【${item.title}】\n\n执行建议（AI Agent 生成）：\n\n1. 分析任务需求和关键节点，明确各阶段交付物的质量标准\n2. 协调相关团队资源，确保人员配置满足任务需求\n3. 建立进度跟踪机制，每周进行进度评审和调整\n4. 识别潜在风险点，提前制定应对预案\n5. 在任务完成后进行复盘总结，沉淀经验教训`,
          files: [],
        });
        setSuggestionLoading(false);
      }, 800);
    }
  };

  const eventsByDate = useMemo(() => {
    const map: Record<string, CalendarEvent[]> = {};
    if (useMock) {
      MOCK_EVENTS.forEach(e => {
        if (!map[e.date]) map[e.date] = [];
        map[e.date].push({ ...e, source: 'mock' as any });
      });
    } else {
      // 真实模式：合并 WBS 任务 + 日程
      // WBS 任务：按日期范围展开（start_time → end_time）
      wbsTasks.forEach(t => {
        if (!t.start_time) return;
        const start = dayjs(t.start_time);
        const end = t.end_time ? dayjs(t.end_time) : start;
        for (let d = start; d.isBefore(end.add(1, 'day')) || d.isSame(end, 'day'); d = d.add(1, 'day')) {
          const ds = d.format('YYYY-MM-DD');
          if (!map[ds]) map[ds] = [];
          map[ds].push({
            date: ds,
            type: t.is_completed ? 'task' : (t.status === 'Pending' ? 'review' : 'milestone'),
            title: t.name,
            project: t.project_name,
          });
        }
      });
      // 日程
      realSchedules.forEach(s => {
        const occurrence = s.scheduled_at || `${s.schedule_date}T00:00:00`;
        const ds = dayjs(occurrence).format('YYYY-MM-DD');
        const time = s.scheduled_at ? dayjs(occurrence).format('HH:mm') : undefined;
        if (!map[ds]) map[ds] = [];
        map[ds].push({
          date: ds,
          type: s.type === 'project' ? 'meeting' : 'task',
          title: time ? `${time} ${s.name}` : s.name,
          project: s.project_name || '个人日程',
          time,
        });
      });
    }
    return map;
  }, [useMock, realSchedules, wbsTasks]);

  const selectedEvents = useMemo(() => {
    const dateStr = selectedDate.format('YYYY-MM-DD');
    return eventsByDate[dateStr] || [];
  }, [selectedDate, eventsByDate]);

  const todayEvents = useMemo(() => {
    const today = dayjs().format('YYYY-MM-DD');
    return eventsByDate[today] || [];
  }, [eventsByDate]);

  const teamScheduleGroups = useMemo<TeamScheduleDateGroup[]>(() => {
    const byDate = new Map<string, ScheduleItem[]>();
    teamSchedules.forEach(schedule => {
      const dateKey = dayjs(schedule.scheduled_at || schedule.schedule_date).format('YYYY-MM-DD');
      byDate.set(dateKey, [...(byDate.get(dateKey) || []), schedule]);
    });
    return [...byDate.entries()].map(([dateKey, schedules]) => {
      const byCreator = new Map<string, ScheduleItem[]>();
      schedules.forEach(schedule => {
        const creator = schedule.creator_name || '未记录创建人';
        byCreator.set(creator, [...(byCreator.get(creator) || []), schedule]);
      });
      return {
        date: dateKey,
        schedules,
        creators: [...byCreator.entries()].map(([name, creatorSchedules]) => ({
          name,
          schedules: creatorSchedules,
        })),
      };
    }).sort((a, b) => {
      const today = dayjs().format('YYYY-MM-DD');
      const aIsHistory = a.date < today;
      const bIsHistory = b.date < today;
      if (aIsHistory !== bIsHistory) return aIsHistory ? 1 : -1;
      return a.date.localeCompare(b.date);
    });
  }, [teamSchedules]);

  const teamAgendaSummary = useMemo(() => {
    const today = dayjs().format('YYYY-MM-DD');
    const sevenDaysLater = dayjs().add(7, 'day').endOf('day');
    return {
      today: teamSchedules.filter(schedule => schedule.schedule_date === today).length,
      upcoming: teamSchedules.filter(schedule => {
        const occurrence = dayjs(schedule.scheduled_at || schedule.schedule_date);
        return occurrence.isAfter(dayjs().startOf('day')) && occurrence.isBefore(sevenDaysLater);
      }).length,
      people: new Set(teamSchedules.map(schedule => schedule.creator_id || schedule.creator_name)).size,
    };
  }, [teamSchedules]);

  const teamScheduleCollapseItems = (groups: TeamScheduleDateGroup[]) => groups.map(group => ({
    key: group.date,
    label: (
      <Space size={8} wrap>
        <Text strong>{dayjs(group.date).format('M月D日 dddd')}</Text>
        <Tag color="blue">{group.schedules.length} 条</Tag>
        <Text type="secondary" style={{ fontSize: 12 }}>{group.creators.length} 人安排</Text>
      </Space>
    ),
    children: (
      <div style={{ display: 'grid', gap: 12 }}>
        {group.creators.map(creator => (
          <div key={creator.name} style={{ borderLeft: '3px solid #bfdbfe', paddingLeft: 10 }}>
            <Space size={6} style={{ marginBottom: 6 }}>
              <Avatar size={22} style={{ background: '#2563eb', fontSize: 11 }}>{creator.name.slice(0, 1)}</Avatar>
              <Text strong style={{ fontSize: 13 }}>{creator.name}</Text>
              <Text type="secondary" style={{ fontSize: 12 }}>{creator.schedules.length} 条日程</Text>
            </Space>
            <div style={{ display: 'grid', gap: 6 }}>
              {creator.schedules.map(schedule => (
                <div key={schedule.id} style={{ padding: '8px 10px', background: '#f8fafc', borderRadius: 8 }}>
                  <Space size={[6, 4]} wrap>
                    <Tag color={schedule.type === 'project' ? 'purple' : 'blue'} style={{ margin: 0 }}>
                      {schedule.scheduled_at ? dayjs(schedule.scheduled_at).format('HH:mm') : '全天'}
                    </Tag>
                    <Text strong style={{ fontSize: 13 }}>{schedule.name}</Text>
                    {schedule.project_name && <Tag style={{ margin: 0 }}>{schedule.project_name}</Tag>}
                  </Space>
                  <div style={{ color: '#64748b', fontSize: 12, lineHeight: 1.6, marginTop: 4, whiteSpace: 'pre-wrap' }}>
                    {schedule.description || '未填写日程说明'}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    ),
  }));

  const dateCellRender: CalendarProps<Dayjs>['cellRender'] = (current, info) => {
    if (info.type !== 'date') return info.originNode;
    const dateStr = current.format('YYYY-MM-DD');
    const events = eventsByDate[dateStr] || [];
    const maxShow = 2;

    return (
      <div style={{ minHeight: 50 }}>
        <div style={{ textAlign: 'right', marginBottom: 2 }}>
          <span style={{
            fontSize: 13,
            color: current.isSame(dayjs(), 'day') ? '#fff' : '#94a3b8',
            background: current.isSame(dayjs(), 'day') ? '#3b82f6' : 'transparent',
            borderRadius: '50%',
            width: 26, height: 26, display: 'inline-flex',
            alignItems: 'center', justifyContent: 'center',
            fontWeight: current.isSame(dayjs(), 'day') ? 600 : 400,
          }}>
            {current.date()}
          </span>
        </div>
        {events.slice(0, maxShow).map((ev, i) => {
          const cfg = EVENT_TYPE_CONFIG[ev.type];
          return (
            <div key={i} style={{
              fontSize: 10, lineHeight: '18px', padding: '0 4px',
              marginBottom: 1, borderRadius: 3,
              background: cfg.bg, color: cfg.color,
              whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis',
              cursor: 'pointer',
            }}>
              <span style={{ marginRight: 3, fontSize: 9 }}>●</span>
              {ev.title}
            </div>
          );
        })}
        {events.length > maxShow && (
          <div style={{ fontSize: 9, color: '#64748b', padding: '0 4px' }}>
            +{events.length - maxShow} 更多
          </div>
        )}
      </div>
    );
  };

  // ─── 移动端视图 ───
  if (isMobile) {
    return (
      <div style={{ padding: '8px 4px' }}>
        <Row gutter={[8, 8]} style={{ marginBottom: 12 }}>
          <Col span={12}>
            <Card style={{ borderRadius: 10, background: 'linear-gradient(135deg, #0f172a, #1e293b)', border: '1px solid rgba(59,130,246,0.15)' }} bodyStyle={{ padding: '12px 14px' }}>
              <Statistic title={<span style={{ color: '#94a3b8', fontSize: 11 }}>今日待办</span>} value={todayTodos.length} suffix="项" valueStyle={{ color: '#3b82f6', fontSize: 26, fontWeight: 700 }} />
            </Card>
          </Col>
          <Col span={12}>
            <Card style={{ borderRadius: 10, background: 'linear-gradient(135deg, #0f172a, #1e293b)', border: '1px solid rgba(239,68,68,0.15)' }} bodyStyle={{ padding: '12px 14px' }}>
              <Statistic title={<span style={{ color: '#94a3b8', fontSize: 11 }}>高优先级</span>} value={highPriorityCount} suffix="项" valueStyle={{ color: '#ef4444', fontSize: 26, fontWeight: 700 }} />
            </Card>
          </Col>
        </Row>

        <Segmented
          block
          value={viewMode}
          onChange={v => setViewMode(v as string)}
          options={[
            { label: '📅 日程', value: 'calendar' },
            { label: '✅ 待办', value: 'todos' },
            { label: '📋 动态', value: 'activity' },
          ]}
          style={{ marginBottom: 12, background: '#1e293b' }}
        />

        {viewMode === 'calendar' && (
          <>
            <Card title={<Space><CalendarOutlined style={{ color: '#3b82f6' }} /><Text style={{ color: '#e2e8f0' }}>今日日程</Text></Space>}
              style={{ marginBottom: 10, borderRadius: 10, background: '#0f172a', border: '1px solid rgba(59,130,246,0.1)' }}
              bodyStyle={{ padding: '8px 12px' }}
              headStyle={{ borderBottom: '1px solid rgba(255,255,255,0.06)', minHeight: 40 }}
            >
              {todayEvents.length === 0 ? (
                <div style={{ textAlign: 'center', padding: 20, color: '#64748b' }}>今日暂无日程安排</div>
              ) : (
                <Timeline items={todayEvents.map(ev => {
                  const cfg = EVENT_TYPE_CONFIG[ev.type];
                  return {
                    color: cfg.color,
                    children: (
                      <div>
                        <div style={{ color: '#e2e8f0', fontSize: 13, fontWeight: 500 }}>{ev.title}</div>
                        <div style={{ color: '#64748b', fontSize: 11 }}>{ev.project}</div>
                        <Tag style={{ marginTop: 3, background: cfg.bg, border: 'none', color: cfg.color, fontSize: 9 }}>{cfg.label}</Tag>
                      </div>
                    ),
                  };
                })} />
              )}
            </Card>
            <Calendar fullscreen={false} value={selectedDate} onChange={d => setSelectedDate(d)}
              cellRender={dateCellRender}
              style={{ borderRadius: 10, overflow: 'hidden', background: '#0f172a', border: '1px solid rgba(59,130,246,0.1)' }}
            />
          </>
        )}

        {viewMode === 'todos' && (
          <Card style={{ borderRadius: 10, background: '#0f172a', border: '1px solid rgba(59,130,246,0.1)' }}>
            <List dataSource={todoItems} renderItem={item => (
              <List.Item style={{ borderBottom: '1px solid rgba(255,255,255,0.04)', padding: '10px 0' }}>
                <List.Item.Meta
                  avatar={<CheckCircleOutlined style={{ color: item.done ? '#10b981' : '#475569', fontSize: 18 }} />}
                  title={<Text style={{ color: item.done ? '#64748b' : '#e2e8f0', textDecoration: item.done ? 'line-through' : 'none', fontSize: 13 }}>{item.title}</Text>}
                  description={
                    <Space size={6}>
                      <Text style={{ fontSize: 10, color: '#475569' }}>{item.project}</Text>
                      <Tag color={item.priority === 'high' ? 'red' : item.priority === 'medium' ? 'orange' : 'blue'} style={{ fontSize: 9 }}>
                        {item.priority === 'high' ? '高' : item.priority === 'medium' ? '中' : '低'}
                      </Tag>
                    </Space>
                  }
                />
              </List.Item>
            )} />
          </Card>
        )}

        {viewMode === 'activity' && (
          <Card style={{ borderRadius: 10, background: '#0f172a', border: '1px solid rgba(59,130,246,0.1)' }}>
            <Timeline key={useMock ? 'mock-mob' : 'real-mob'}
              items={displayActivities.map(a => ({
              color: a.color,
              children: (
                <div>
                  <Text style={{ color: '#e2e8f0', fontSize: 12 }}>
                    <Text strong style={{ color: a.color }}>{a.user}</Text> {a.action}<Text strong>{a.target}</Text>
                  </Text>
                  <div><Text style={{ color: '#475569', fontSize: 10 }}>{a.project} · {a.time}</Text></div>
                </div>
              ),
            }))} />
          </Card>
        )}
      </div>
    );
  }

  // ─── 桌面端视图 ───
  return (
    <div style={{ padding: '4px 0' }}>
      {/* 顶部快捷操作栏 */}
      <Row gutter={[16, 16]} style={{ marginBottom: 20 }}>
        <Col flex="1" style={{ minWidth: 0 }}>
          <div>
            <Title level={3} style={{ margin: 0, color: '#1e293b' }}>
              <ScheduleOutlined style={{ marginRight: 10, color: '#3b82f6' }} />
              工作台
            </Title>
            <Text type="secondary" style={{ fontSize: 13 }}>
              {dayjs().format('YYYY年M月D日 dddd')} · 欢迎回来，{dayjs().hour() < 12 ? '上午' : dayjs().hour() < 18 ? '下午' : '晚上'}好
            </Text>
          </div>
        </Col>
        <Col>
          <Space>
            {isAdmin && (
              <Tooltip title={useMock ? '当前显示在管项目数据' : '当前显示上线活跃数据'}>
                <Space size={4}>
                  <Text style={{ fontSize: 11, color: '#94a3b8' }}>在管</Text>
                  <Switch size="small" checked={!useMock} onChange={v => setUseMock(!v)} />
                  <Text style={{ fontSize: 11, color: '#94a3b8' }}>上线</Text>
                </Space>
              </Tooltip>
            )}
            <Button type="primary" icon={<PlusOutlined />} style={{ borderRadius: 8 }}
              onClick={() => setScheduleModalOpen(true)}>
              新建日程
            </Button>
            <Tooltip title={showBadge ? '今日尚未填写日志，请及时填写' : '今日日志已完成'}>
              <Badge dot={showBadge} color="red" offset={[-4, 4]}>
                <Dropdown
                  menu={{
                    items: [
                      { key: 'department', label: '填写部门日志', onClick: () => setDailyLogMode('department') },
                      { key: 'project', label: '填写项目日志', onClick: () => setDailyLogMode('project') },
                    ],
                  }}
                >
                  <Button icon={<FileTextOutlined />} style={{ borderRadius: 8, borderColor: showBadge ? '#ef4444' : undefined }}>
                    写日志
                  </Button>
                </Dropdown>
              </Badge>
            </Tooltip>
            <Button icon={<FileTextOutlined />} style={{ borderRadius: 8 }} onClick={() => setDailyLogLibraryOpen(true)}>
              日志库
            </Button>
          </Space>
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        {/* 左侧：日历 + 详情 */}
        <Col xs={24} lg={16}>
          {/* 统计小卡片 */}
          <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
            {[
              { label: '待办任务', value: useMock ? todayTodos.length : wbsTasks.filter(t => !t.is_completed && t.status !== 'Completed').length, unit: '项', icon: <ClockCircleOutlined />, color: '#3b82f6', bg: 'rgba(59,130,246,0.06)' },
              { label: 'WBS 任务', value: useMock ? MOCK_EVENTS.length : wbsTasks.length, unit: '项', icon: <CalendarOutlined />, color: '#10b981', bg: 'rgba(16,185,129,0.06)' },
              { label: '进行中项目', value: activeProjectCount, unit: '个', icon: <ProjectOutlined />, color: '#00d4ff', bg: 'rgba(0,212,255,0.06)' },
              { label: '团队在线', value: teamOnline, unit: '人', icon: <TeamOutlined />, color: '#7c3aed', bg: 'rgba(124,58,237,0.06)' },
            ].map((s, i) => (
              <Col xs={12} sm={6} key={i}>
                <Card style={{ borderRadius: 10, background: '#fff', border: '1px solid #f1f5f9' }} bodyStyle={{ padding: '14px 16px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                    <div style={{ width: 40, height: 40, borderRadius: 10, background: s.bg, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 18, color: s.color }}>
                      {s.icon}
                    </div>
                    <div>
                      <div style={{ color: '#94a3b8', fontSize: 11 }}>{s.label}</div>
                      <div style={{ fontSize: 22, fontWeight: 700, color: '#1e293b', fontFamily: 'monospace' }}>
                        {s.value}<span style={{ fontSize: 12, color: '#94a3b8', marginLeft: 3, fontWeight: 400 }}>{s.unit}</span>
                      </div>
                    </div>
                  </div>
                </Card>
              </Col>
            ))}
          </Row>

          {/* 日历 */}
          <Card
            title={<Space><CalendarOutlined style={{ color: '#3b82f6' }} /><Text strong>{canViewTeamAgenda ? '我的日程与任务' : '项目日程'}</Text></Space>}
            style={{ borderRadius: 12, border: '1px solid #f1f5f9', marginBottom: 16 }}
            bodyStyle={{ padding: '8px 16px 16px' }}
          >
            <Calendar
              fullscreen
              value={selectedDate}
              onChange={d => setSelectedDate(d)}
              cellRender={dateCellRender}
            />
            <div style={{ display: 'flex', gap: 16, justifyContent: 'center', paddingTop: 8, flexWrap: 'wrap' }}>
              {Object.entries(EVENT_TYPE_CONFIG).map(([key, cfg]) => (
                <span key={key} style={{ fontSize: 11, color: '#94a3b8', display: 'flex', alignItems: 'center', gap: 4 }}>
                  <span style={{ width: 8, height: 8, borderRadius: 2, background: cfg.color }} />
                  {cfg.label}
                </span>
              ))}
            </div>
          </Card>

          {/* 选中日期详情 */}
          {selectedEvents.length > 0 && (
            <Card
              title={<Space><CalendarOutlined style={{ color: '#3b82f6' }} /><Text strong>{selectedDate.format('M月D日')} {canViewTeamAgenda ? '我的日程与任务详情' : '日程详情'}</Text></Space>}
              style={{ borderRadius: 12, border: '1px solid #f1f5f9' }}
              bodyStyle={{ padding: '8px 16px' }}
            >
              <Timeline items={selectedEvents.map(ev => {
                const cfg = EVENT_TYPE_CONFIG[ev.type];
                return {
                  color: cfg.color,
                  children: (
                    <div style={{ padding: '4px 0' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                        <Text strong style={{ color: '#1e293b' }}>{ev.title}</Text>
                        <Tag style={{ background: cfg.bg, border: 'none', color: cfg.color, fontSize: 10 }}>{cfg.label}</Tag>
                      </div>
                      <Text style={{ color: '#94a3b8', fontSize: 12 }}>{ev.project}</Text>
                    </div>
                  ),
                };
              })} />
            </Card>
          )}
        </Col>

        {/* 右侧面板 */}
        <Col xs={24} lg={8}>
          {canViewTeamAgenda && !useMock && (
            <Card
              title={<Space><TeamOutlined style={{ color: '#2563eb' }} /><Text strong>团队日程</Text></Space>}
              extra={<Button type="link" size="small" onClick={() => setTeamAgendaOpen(true)}>查看全部 <RightOutlined /></Button>}
              style={{ borderRadius: 12, border: '1px solid #bfdbfe', marginBottom: 16 }}
              bodyStyle={{ padding: '12px' }}
            >
              <Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 10 }}>
                下列为其他员工创建的日程；个人日程已独立显示在左侧日历中。
              </Text>
              <Row gutter={8} style={{ marginBottom: 10 }}>
                {[
                  { label: '今日', value: teamAgendaSummary.today },
                  { label: '未来 7 天', value: teamAgendaSummary.upcoming },
                  { label: '涉及人员', value: teamAgendaSummary.people },
                ].map(item => (
                  <Col span={8} key={item.label}>
                    <div style={{ textAlign: 'center', padding: '8px 2px', background: '#eff6ff', borderRadius: 8 }}>
                      <div style={{ color: '#1d4ed8', fontSize: 18, fontWeight: 700 }}>{item.value}</div>
                      <div style={{ color: '#64748b', fontSize: 11 }}>{item.label}</div>
                    </div>
                  </Col>
                ))}
              </Row>
              {teamAgendaLoading && teamScheduleGroups.length === 0 ? (
                <div style={{ textAlign: 'center', padding: 16 }}><Spin size="small" /></div>
              ) : teamScheduleGroups.length === 0 ? (
                <div style={{ textAlign: 'center', padding: 16, color: '#94a3b8', fontSize: 13 }}>当前时间范围内暂无其他员工日程</div>
              ) : (
                <Collapse
                  size="small"
                  items={teamScheduleCollapseItems(teamScheduleGroups.slice(0, 4))}
                  defaultActiveKey={[teamScheduleGroups[0].date]}
                />
              )}
            </Card>
          )}
          {/* 待办任务 */}
          <Card
            title={<Space><ClockCircleOutlined style={{ color: '#3b82f6' }} /><Text strong>待办任务</Text><Tag color="blue">{todayTodos.length} 项</Tag></Space>}
            extra={<Button type="link" size="small" onClick={() => setAllTodosModalOpen(true)}>全部 <RightOutlined /></Button>}
            style={{ borderRadius: 12, border: '1px solid #f1f5f9', marginBottom: 16 }}
            bodyStyle={{ padding: '4px 10px' }}
          >
            {todayTodos.map((item, i) => (
              <div key={item.id} style={{
                display: 'flex', alignItems: 'flex-start', gap: 10, padding: '10px 6px',
                borderBottom: i < todayTodos.length - 1 ? '1px solid #f8fafc' : 'none',
              }}>
                <div style={{
                  width: 22, height: 22, borderRadius: 6, marginTop: 1, flexShrink: 0,
                  background: item.priority === 'high' ? 'rgba(239,68,68,0.1)' : item.priority === 'medium' ? 'rgba(245,158,11,0.1)' : 'rgba(59,130,246,0.1)',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                }}>
                  <div style={{
                    width: 8, height: 8, borderRadius: '50%',
                    background: item.priority === 'high' ? '#ef4444' : item.priority === 'medium' ? '#f59e0b' : '#3b82f6',
                  }} />
                </div>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ color: '#1e293b', fontSize: 13, fontWeight: 500 }}>{item.title}</div>
                  <div style={{ color: '#94a3b8', fontSize: 11 }}>
                    <EnvironmentOutlined style={{ fontSize: 10, marginRight: 4 }} />
                    {item.project}
                    <span style={{ margin: '0 6px', color: '#cbd5e1' }}>·</span>
                    截止 {item.due}
                  </div>
                  <Tooltip title="AI Agent 执行建议">
                    <Button type="link" size="small" icon={<RobotOutlined />}
                      style={{ color: '#7c3aed', fontSize: 11, flexShrink: 0, marginTop: 2 }}
                      onClick={() => handleTaskSuggestion(item)}>
                      执行建议
                    </Button>
                  </Tooltip>
                </div>
              </div>
            ))}
            {todayTodos.length === 0 && (
              <div style={{ textAlign: 'center', padding: 24, color: '#94a3b8' }}>🎉 暂无待办任务</div>
            )}
          </Card>

          {/* 近期动态 */}
          <Card
            title={<Space><FireOutlined style={{ color: '#f59e0b' }} /><Text strong>近期动态</Text></Space>}
            style={{ borderRadius: 12, border: '1px solid #f1f5f9' }}
            bodyStyle={{ padding: '8px 16px' }}
          >
            <Timeline key={useMock ? 'mock' : 'real'}
              items={displayActivities.map((a) => ({
              color: a.color,
              children: (
                <div style={{ padding: '2px 0' }}>
                  <Text style={{ fontSize: 12, color: '#1e293b' }}>
                    <Text strong style={{ color: a.color }}>{a.user}</Text> {a.action}
                    <Text strong>「{a.target}」</Text>
                  </Text>
                  <div>
                    <Text style={{ color: '#94a3b8', fontSize: 10 }}>{a.project} · {a.time}</Text>
                  </div>
                </div>
              ),
            }))} />
          </Card>
        </Col>
      </Row>
      {/* 日程Modal */}
      <ScheduleModal open={scheduleModalOpen} onClose={() => setScheduleModalOpen(false)}
        onCreated={() => setScheduleModalOpen(false)} />
      {dailyLogMode && (
        <UnifiedDailyLogModal
          open={Boolean(dailyLogMode)}
          mode={dailyLogMode}
          onClose={() => setDailyLogMode(null)}
          onSubmitted={() => setDailyLogMode(null)}
        />
      )}
      <DailyLogLibraryModal
        open={dailyLogLibraryOpen}
        onClose={() => setDailyLogLibraryOpen(false)}
      />

      <Drawer
        title={<Space><TeamOutlined style={{ color: '#2563eb' }} /><Text strong>全部团队日程</Text><Tag color="blue">{teamSchedules.length} 条</Tag></Space>}
        open={teamAgendaOpen}
        onClose={() => setTeamAgendaOpen(false)}
        width={720}
      >
        <Text type="secondary" style={{ display: 'block', marginBottom: 16 }}>
          按日期和创建人分组展示。每条日程均包含创建人、项目、时间及日程说明。
        </Text>
        {teamScheduleGroups.length === 0 ? (
          <div style={{ textAlign: 'center', padding: 40, color: '#94a3b8' }}>暂无团队日程</div>
        ) : (
          <Collapse items={teamScheduleCollapseItems(teamScheduleGroups)} defaultActiveKey={[teamScheduleGroups[0].date]} />
        )}
        {teamAgendaHasMore && (
          <div style={{ textAlign: 'center', marginTop: 16 }}>
            <Button loading={teamAgendaLoading} onClick={loadMoreTeamSchedules}>加载更多日程</Button>
          </div>
        )}
      </Drawer>

      {/* ── 全部待办任务 Modal ── */}
      <Modal
        title={<Space><ClockCircleOutlined style={{ color: '#3b82f6' }} /><Text strong>全部待办任务</Text><Tag color="blue">{todoItems.length} 项</Tag></Space>}
        open={allTodosModalOpen}
        onCancel={() => setAllTodosModalOpen(false)}
        footer={null}
        width={700}
        bodyStyle={{ maxHeight: 500, overflow: 'auto', padding: '8px 16px' }}
      >
        {todoItems.map((item, i) => (
          <div key={item.id} style={{
            display: 'flex', alignItems: 'flex-start', gap: 10, padding: '10px 6px',
            borderBottom: i < todoItems.length - 1 ? '1px solid #f8fafc' : 'none',
          }}>
            <div style={{
              width: 22, height: 22, borderRadius: 6, marginTop: 1, flexShrink: 0,
              background: item.priority === 'high' ? 'rgba(239,68,68,0.1)' : item.priority === 'medium' ? 'rgba(245,158,11,0.1)' : 'rgba(59,130,246,0.1)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <div style={{
                width: 8, height: 8, borderRadius: '50%',
                background: item.priority === 'high' ? '#ef4444' : item.priority === 'medium' ? '#f59e0b' : '#3b82f6',
              }} />
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <Text style={{ color: item.done ? '#94a3b8' : '#1e293b', fontSize: 13, fontWeight: 500, textDecoration: item.done ? 'line-through' : 'none' }}>
                  {item.title}
                </Text>
                <Tag color={item.priority === 'high' ? 'red' : item.priority === 'medium' ? 'orange' : 'blue'} style={{ fontSize: 9 }}>
                  {item.priority === 'high' ? '高' : item.priority === 'medium' ? '中' : '低'}
                </Tag>
                {item.done && <Tag color="green" style={{ fontSize: 9 }}>已完成</Tag>}
              </div>
              <div style={{ color: '#94a3b8', fontSize: 11 }}>
                <EnvironmentOutlined style={{ fontSize: 10, marginRight: 4 }} />
                {item.project}
                <span style={{ margin: '0 6px', color: '#cbd5e1' }}>·</span>
                截止 {item.due}
              </div>
            </div>
            <Tooltip title="AI Agent 执行建议">
              <Button type="link" size="small" icon={<RobotOutlined />}
                style={{ color: '#7c3aed', fontSize: 11, flexShrink: 0 }}
                onClick={() => { setAllTodosModalOpen(false); handleTaskSuggestion(item); }}>
                执行建议
              </Button>
            </Tooltip>
          </div>
        ))}
        {todoItems.length === 0 && (
          <div style={{ textAlign: 'center', padding: 24, color: '#94a3b8' }}>🎉 暂无待办任务</div>
        )}
      </Modal>

      {/* ── 执行建议 Modal ── */}
      <Modal
        title={<Space><RobotOutlined style={{ color: '#7c3aed' }} /><Text strong>AI 执行建议</Text><Tag color="purple">{suggestionTodoTitle}</Tag></Space>}
        open={suggestionModalOpen}
        onCancel={() => setSuggestionModalOpen(false)}
        footer={<Button onClick={() => setSuggestionModalOpen(false)}>关闭</Button>}
        width={650}
      >
        {suggestionLoading ? (
          <div style={{ textAlign: 'center', padding: 40 }}>
            <Spin size="large" />
            <div style={{ color: '#94a3b8', marginTop: 16 }}>AI Agent 正在分析任务并生成执行建议...</div>
          </div>
        ) : (
          <div>
            <div style={{
              background: 'linear-gradient(135deg, rgba(124,58,237,0.06), rgba(124,58,237,0.02))',
              border: '1px solid rgba(124,58,237,0.1)',
              borderRadius: 10,
              padding: '16px 20px',
              whiteSpace: 'pre-wrap',
              color: '#1e293b',
              fontSize: 13,
              lineHeight: 1.8,
              maxHeight: 400,
              overflow: 'auto',
            }}>
              {suggestionData?.advice || '无法获取建议'}
            </div>
            {suggestionData?.files && suggestionData.files.length > 0 && (
              <div style={{ marginTop: 16 }}>
                <Text strong style={{ fontSize: 13, color: '#1e293b' }}>相关参考文件：</Text>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 8 }}>
                  {suggestionData.files.map((f: any, i: number) => (
                    <Tag key={i} color="purple" style={{ fontSize: 11 }}>{f.name || f.title || `文件${i + 1}`}</Tag>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
};

export default Workspace;
