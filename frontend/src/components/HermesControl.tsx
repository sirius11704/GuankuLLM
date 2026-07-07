import React, { useEffect, useState, useCallback } from 'react';
import {
  Card, Row, Col, Button, Tag, Space, Typography, Statistic, Table,
  Modal, message, Badge, Alert, Empty, Progress, Grid, Tabs, Form,
  Input, Select, Descriptions, Radio, List, Divider, Spin, Switch,
} from 'antd';
import {
  CheckCircleOutlined, CloseCircleOutlined, SyncOutlined, ThunderboltOutlined,
  BugOutlined, ToolOutlined, StopOutlined, ReloadOutlined, DashboardOutlined,
  ApiOutlined, TeamOutlined, MessageOutlined, BarChartOutlined, DatabaseOutlined,
  ExperimentOutlined, LinkOutlined, UserOutlined, SearchOutlined, RobotOutlined,
  PlusOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import client from '../api/client';
import AgentManagement from './AgentManagement';

const { Title, Text } = Typography;
const { useBreakpoint } = Grid;
const { TextArea } = Input;
const { Option } = Select;

const cardStyle: React.CSSProperties = { borderRadius: 12, marginBottom: 16 };
const solidBg = 'linear-gradient(180deg, #ffffff 0%, #f7faff 100%)';

// ─── Types ───
interface HealthData { ok: boolean; version: string; response_ms: number; error?: string }
interface SystemStatus { active_model: string; deepseek_model: string; hermes_online: boolean; binding_count: number; today_messages: number }
interface TaskItem { id: string; caller: string; elapsed_sec: number; prompt_preview: string }
interface TasksData { active_count: number; tasks: TaskItem[]; error?: string }
interface CheckItem { name: string; ok: boolean; detail: string }
interface DiagnoseResult { ok: boolean; checks: CheckItem[]; recommendation: string }
interface RepairResult { ok: boolean; message: string; results: { step: string; ok: boolean; detail: string }[]; recovery_cmd?: string }
interface UsageData { date: string; total_messages: number; total_tokens: number; total_cost: number; bindings: any[]; token_users: any[] }
interface KBStats { total: number; by_category: { category: string; count: number }[] }
interface WeComStatus { online: boolean; active_bindings: number; archived_bindings: number; today_messages: number; last_active: string; last_message_at: string; current_bot_id: string; current_corp_id: string }
interface WeComBindingRec { id: number; wecom_user_id: string; wecom_name: string; username: string; full_name: string; priority: string; daily_limit: number; messages_today: number; is_active: boolean; last_active: string }
interface WeComMsgLogItem { id: number; msgid: string; wecom_user_id: string; username: string; direction: string; content_preview: string; chat_type: string; created_at: string }
interface PersonaData { id: number; binding_id: number; system_user_id: number; agent_key: string; self_name: string; user_title: string; capabilities: string; custom_prompt: string; extracted_skills: string; conversation_count_since_skill_update: number; skill_version: number; conversation_total: number; created_at: string; updated_at: string }
interface PersonaListItem { binding_id: number; wecom_user_id: string; wecom_name: string; system_user_id: number; username: string; full_name: string; has_persona: boolean; persona: PersonaData | null }

// Feishu types
interface FeishuBotConfig {
    id: number;
    agent_key: string;
    bot_name: string;
    app_id: string;
    app_secret: string;
    is_enabled: boolean;
    is_connected: boolean;
    connected_since?: string;
    created_at: string;
    updated_at: string;
}
interface FeishuUserBindingItem {
    id: number;
    feishu_union_id: string;
    feishu_name: string;
    system_user_id: number | null;
    system_username: string;
    is_active: boolean;
    created_at: string;
}
interface FeishuStatus {
    configured_bots: number;
    connected_bots: number;
    bots: Record<string, { bot_name: string; agent_key: string; is_connected: boolean; connected_since?: string }>;
}
interface FeishuAgentStats {
    [agent_key: string]: {
        bot_name: string; app_id: string; is_connected: boolean; connected_since: string;
        total_conversations: number; recent_conversations: number;
        last_message_at: string; last_message_preview: string;
        active_users: number; is_enabled: boolean;
    };
}
interface FeishuConversationItem {
    id: number; username: string; agent_key: string;
    user_message: string; hermes_reply: string; created_at: string;
}

// Phase 1: 飞书报表推送
interface FeishuReportScheduleItem {
    id: number; bot_id: number; report_type: string; cron_expression: string;
    target_chat_ids: string; is_enabled: boolean;
    last_sent_at: string | null; last_error: string;
    created_at: string; updated_at: string;
}

const REPORT_LABELS: Record<string, string> = {
    daily: '日报', weekly: '周报', token: 'Token 用量', alert: '告警',
};

const CRON_PRESETS: { value: string; label: string }[] = [
    { value: '0 9 * * *', label: '每天 9:00' },
    { value: '0 9 * * 1', label: '每周一 9:00' },
    { value: '0 */2 * * *', label: '每 2 小时' },
    { value: '0 */4 * * *', label: '每 4 小时' },
    { value: '*/30 * * * *', label: '每 30 分钟' },
];

const HermesControl: React.FC = () => {
  const screens = useBreakpoint();
  const isMobile = !screens.md;

  // Engine state
  const [health, setHealth] = useState<HealthData | null>(null);
  const [sysStatus, setSysStatus] = useState<SystemStatus | null>(null);
  const [tasks, setTasks] = useState<TasksData | null>(null);
  const [loading, setLoading] = useState(false);
  const [diagnosing, setDiagnosing] = useState(false);
  const [repairing, setRepairing] = useState(false);
  const [diagnoseResult, setDiagnoseResult] = useState<DiagnoseResult | null>(null);
  const [repairResult, setRepairResult] = useState<RepairResult | null>(null);
  const [diagnoseOpen, setDiagnoseOpen] = useState(false);
  const [repairOpen, setRepairOpen] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(true);

  // WeChat state
  const [wecomStatus, setWecomStatus] = useState<WeComStatus | null>(null);
  const [wecomBindings, setWecomBindings] = useState<WeComBindingRec[]>([]);
  const [wecomMessages, setWecomMessages] = useState<WeComMsgLogItem[]>([]);
  const [wecomMsgTotal, setWecomMsgTotal] = useState(0);
  const [wecomMsgPage, setWecomMsgPage] = useState(1);
  const [msgFilterUser, setMsgFilterUser] = useState('');
  const [bindingFilter, setBindingFilter] = useState<'active'|'archived'|'all'>('active');

  // Usage + KB
  const [usage, setUsage] = useState<UsageData | null>(null);
  const [kbStats, setKbStats] = useState<KBStats | null>(null);
  const [activeTab, setActiveTab] = useState('engine');

  // Persona state
  const [personaList, setPersonaList] = useState<PersonaListItem[]>([]);
  const [personaEditOpen, setPersonaEditOpen] = useState(false);
  const [personaEditing, setPersonaEditing] = useState<PersonaListItem | null>(null);
  const [personaForm] = Form.useForm();
  const [personaSkillsModal, setPersonaSkillsModal] = useState(false);
  const [personaSkillsData, setPersonaSkillsData] = useState<PersonaData | null>(null);
  const [personaSkillsExtracting, setPersonaSkillsExtracting] = useState(false);
  const [personaConvModal, setPersonaConvModal] = useState(false);
  const [personaConvData, setPersonaConvData] = useState<{total:number;conversations:any[]}>({total:0,conversations:[]});
  const [personaConvLoading, setPersonaConvLoading] = useState(false);
  const [agentOptions, setAgentOptions] = useState<{value:string;label:string}[]>([]);

  // Feishu channel state
  const [feishuBots, setFeishuBots] = useState<FeishuBotConfig[]>([]);
  const [feishuBindings, setFeishuBindings] = useState<FeishuUserBindingItem[]>([]);
  const [feishuStatus, setFeishuStatus] = useState<FeishuStatus | null>(null);
  const [feishuAgentStats, setFeishuAgentStats] = useState<FeishuAgentStats>({});
  const [feishuConversations, setFeishuConversations] = useState<FeishuConversationItem[]>([]);
  const [feishuDetailModal, setFeishuDetailModal] = useState<string>(''); // agent_key for detail modal
  const [feishuBotModalOpen, setFeishuBotModalOpen] = useState(false);
  const [feishuBotEditing, setFeishuBotEditing] = useState<FeishuBotConfig | null>(null);
  const [feishuBotForm] = Form.useForm();

  // Phase 1: 飞书报表推送 state
  const [reportSchedules, setReportSchedules] = useState<FeishuReportScheduleItem[]>([]);
  const [reportModalOpen, setReportModalOpen] = useState(false);
  const [reportEditing, setReportEditing] = useState<FeishuReportScheduleItem | null>(null);
  const [reportForm] = Form.useForm();
  const [reportSending, setReportSending] = useState<number | null>(null); // schedule_id currently sending

  // Detail view state
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailTitle, setDetailTitle] = useState('');
  const [detailContent, setDetailContent] = useState('');

  // ─── Engine fetch ───
  const fetchEngine = useCallback(async () => {
    setLoading(true);
    try {
      const [h, s, t] = await Promise.all([
        client.get('/hermes-control/health'),
        client.get('/hermes-control/system-status'),
        client.get('/hermes-control/tasks'),
      ]);
      setHealth(h.data); setSysStatus(s.data); setTasks(t.data);
    } catch {} finally { setLoading(false); }
  }, []);

  // ─── WeChat fetch ───
  const fetchWecomStatus = async () => { try { const r = await client.get('/wecom/admin/status'); setWecomStatus(r.data); } catch {} };
  const fetchWecomBindings = async (filter?: 'active'|'archived'|'all') => {
    try { const r = await client.get('/wecom/admin/bindings', { params: { show: filter||bindingFilter } }); setWecomBindings(r.data); } catch {}
  };
  const fetchWecomMessages = async (page=1, userId='', msgStatus?: string) => {
    try {
      const p: any = { limit: 50, offset: (page-1)*50 };
      if (userId) p.user_id = userId;
      p.status = msgStatus || bindingFilter;
      const r = await client.get('/wecom/admin/messages', { params: p });
      setWecomMessages(r.data.items); setWecomMsgTotal(r.data.total);
    } catch {}
  };

  // ─── Usage fetch ───
  const fetchUsage = useCallback(async () => {
    try {
      const [u, k] = await Promise.all([
        client.get('/hermes-control/daily-usage'),
        client.get('/hermes-control/kb-stats'),
      ]);
      setUsage(u.data); setKbStats(k.data);
    } catch {}
  }, []);

  const fetchAll = useCallback(async () => {
    await Promise.all([fetchEngine(), fetchWecomStatus(), fetchWecomBindings(), fetchUsage()]);
  }, [fetchEngine, fetchUsage]);

  useEffect(() => { fetchAll(); fetchWecomMessages(); }, []);
  useEffect(() => { if (!autoRefresh) return; const iv = setInterval(fetchAll, 15000); return () => clearInterval(iv); }, [autoRefresh, fetchAll]);

  // ─── Persona fetch ───
  const fetchAgentOptions = async () => {
    try {
      const r = await client.get('/agents/');
      const opts = (r.data||[]).filter((a:any)=>a.is_active).map((a:any)=>({value:a.agent_key,label:a.name+' ('+a.agent_key+')'}));
      const builtins: {value:string;label:string}[] = [
        {value:'admin',label:'管理员 Agent (系统管理)'},
        {value:'main',label:'main (默认)'},{value:'orchestrator',label:'协调中枢'},{value:'knowledge_consultant',label:'知识顾问'},{value:'project_assistant',label:'项目助理 (PMBOK)'},{value:'market_advisor',label:'市场顾问'},{value:'cost_analyst',label:'造价分析师'},{value:'executive_secretary',label:'执行秘书'},{value:'social_media_manager',label:'新媒体运营师'},{value:'consulting_engineer',label:'咨询工程师'},
        
        {value:'cost_analyst',label:'投资测算师'},
        
        
        {value:'knowledge_consultant',label:'知识顾问 (RAG)'},
      ];
      for (const b of builtins) { if (!opts.find((o:any)=>o.value===b.value)) opts.push(b); }
      setAgentOptions(opts);
    } catch {}
  };

  const fetchPersonas = async () => {
    fetchAgentOptions();
    try { const r = await client.get('/wecom/admin/personas'); setPersonaList(r.data); } catch {}
  };
  useEffect(() => { fetchPersonas(); }, []);

  const handleInitPersona = async (bindingId: number) => {
    try { await client.post('/wecom/admin/personas/init/'+bindingId); message.success('人格配置已创建'); fetchPersonas(); }
    catch(e:any){message.error(e.response?.data?.detail||'创建失败');}
  };
  const handleSavePersona = async () => {
    try {
      const vals = await personaForm.validateFields();
      await client.put('/wecom/admin/personas/'+personaEditing!.persona!.id, vals);
      message.success('已保存'); setPersonaEditOpen(false); fetchPersonas();
    } catch(e:any){ if(e.errorFields) return; message.error(e.response?.data?.detail||'保存失败'); }
  };
  const handleExtractSkills = async (personaId: number) => {
    setPersonaSkillsExtracting(true);
    try { const r=await client.post('/wecom/admin/personas/'+personaId+'/extract-skills'); message.success(r.data.message); fetchPersonas(); }
    catch(e:any){message.error(e.response?.data?.detail||'提取失败');}
    finally{setPersonaSkillsExtracting(false);}
  };
  const handleViewConversations = async (persona: PersonaData) => {
    setPersonaSkillsData(persona); setPersonaConvLoading(true); setPersonaConvModal(true);
    try { const r=await client.get('/wecom/admin/personas/'+persona.id+'/conversations',{params:{limit:50}}); setPersonaConvData(r.data); }
    catch{} finally{setPersonaConvLoading(false);}
  };

  // ─── Feishu handlers ───
  const fetchFeishuBots = async () => {
    try { const res = await client.get('/feishu/bots'); setFeishuBots(res.data?.data || []); } catch { /* ignore */ }
  };
  const fetchFeishuBindings = async () => {
    try { const res = await client.get('/feishu/users'); setFeishuBindings(res.data?.data || []); } catch { /* ignore */ }
  };
  const fetchFeishuStatus = async () => {
    try { const res = await client.get('/feishu/status');
      const d = res.data.data;
      setFeishuStatus(d); setFeishuAgentStats(d.agent_stats || {});
    } catch { /* ignore */ }
  };
  const fetchFeishuConversations = async () => {
    try { const res = await client.get('/feishu/agent-stats');
      setFeishuConversations(res.data?.data?.conversations || []);
    } catch { /* ignore */ }
  };
  const handleSaveFeishuBot = async () => {
    try {
      const vals = await feishuBotForm.validateFields();
      if (feishuBotEditing?.id) {
        await client.put('/feishu/bots/' + feishuBotEditing.id, vals);
        message.success('Bot 已更新');
      } else {
        await client.post('/feishu/bots', vals);
        message.success('Bot 已创建');
      }
      setFeishuBotModalOpen(false);
      fetchFeishuBots(); fetchFeishuStatus();
    } catch (e: any) { if (e.errorFields) return; message.error(e.response?.data?.detail || '操作失败'); }
  };
  const handleDeleteFeishuBot = async (id: number, name: string) => {
    Modal.confirm({
      title: '确认删除', content: '删除 "' + name + '" Bot？将断开其飞书通道。',
      onOk: async () => { await client.delete('/feishu/bots/' + id); message.success('已删除'); fetchFeishuBots(); fetchFeishuStatus(); },
    });
  };
  const handleBindFeishuUser = async (bindingId: number) => {
    Modal.confirm({
      title: '绑定到系统用户',
      content: React.createElement('div', null,
        React.createElement('p', null, '输入系统用户 ID 进行绑定：'),
        React.createElement(Input, { id: 'bind-system-user-id', placeholder: '输入用户 ID', style: { marginTop: 8 } })
      ),
      onOk: async () => {
        const el = document.getElementById('bind-system-user-id') as HTMLInputElement;
        const uid = parseInt(el?.value || '0');
        if (!uid) { message.error('请输入有效用户 ID'); return; }
        await client.post('/feishu/users/' + bindingId + '/bind', { system_user_id: uid });
        message.success('已绑定'); fetchFeishuBindings();
      },
    });
  };
  const handleRestartFeishuGateway = async () => {
    await client.post('/feishu/restart');
    message.success('飞书网关已重启');
    setTimeout(() => { fetchFeishuBots(); fetchFeishuBindings(); fetchFeishuStatus(); }, 2000);
  };

  // ─── Report schedule handlers ───
  const fetchReportSchedules = async () => {
    try {
      const res = await client.get('/feishu/reports/schedules');
      setReportSchedules(res.data?.data || []);
    } catch { /* ignore */ }
  };
  const handleSaveReport = async () => {
    try {
      const vals = await reportForm.validateFields();
      const payload = { ...vals, target_chat_ids: JSON.stringify(vals.target_chat_ids || []) };
      if (reportEditing?.id) {
        await client.put('/feishu/reports/schedules/' + reportEditing.id, payload);
        message.success('报表调度已更新');
      } else {
        await client.post('/feishu/reports/schedules', payload);
        message.success('报表调度已创建');
      }
      setReportModalOpen(false);
      fetchReportSchedules();
    } catch (e: any) { if (e.errorFields) return; message.error(e.response?.data?.detail || '操作失败'); }
  };
  const handleDeleteReport = async (id: number, type: string) => {
    Modal.confirm({
      title: '确认删除', content: '删除此 ' + (REPORT_LABELS[type] || type) + ' 调度？',
      onOk: async () => { await client.delete('/feishu/reports/schedules/' + id); message.success('已删除'); fetchReportSchedules(); },
    });
  };
  const handleSendNow = async (scheduleId: number) => {
    setReportSending(scheduleId);
    try {
      await client.post('/feishu/reports/send-now/' + scheduleId);
      message.success('报表已发送');
      fetchReportSchedules();
    } catch (e: any) { message.error(e.response?.data?.detail || '发送失败'); }
    finally { setReportSending(null); }
  };

  // ─── Memory management state ───
  interface MemoryItemRec { id: number; key: string; value: string; confidence: number; category: string; source: string; updated_at: string; created_at: string; }
  interface UserMemoryData { user_id: number; username: string; full_name: string; count: number; memories: MemoryItemRec[]; }
  interface MemoryStatsData { total_memories: number; users_with_memory: number; high_confidence: number; by_source: Record<string,number>; by_category: Record<string,number>; }
  const [memoryData, setMemoryData] = useState<UserMemoryData | null>(null);
  const [memoryStats, setMemoryStats] = useState<MemoryStatsData | null>(null);
  const [memorySearchUser, setMemorySearchUser] = useState('');
  const [memoryEditOpen, setMemoryEditOpen] = useState(false);
  const [memoryEditing, setMemoryEditing] = useState<MemoryItemRec | null>(null);
  const [memForm] = Form.useForm();

  const fetchMemoriesForUser = async (userId: number) => {
    try { const r = await client.get('/hermes-control/memory/' + userId); setMemoryData(r.data); } catch {}
  };
  const fetchMemoryStats = async () => {
    try { const r = await client.get('/hermes-control/memory-stats'); setMemoryStats(r.data); } catch {}
  };
  const handleSaveMemory = async () => {
    try {
      const vals = await memForm.validateFields();
      await client.put('/hermes-control/memory/' + memoryEditing!.id, vals);
      message.success('记忆已更新');
      setMemoryEditOpen(false);
      if (memoryData) fetchMemoriesForUser(memoryData.user_id);
      fetchMemoryStats();
    } catch (e: any) { if (e.errorFields) return; message.error(e.response?.data?.detail || '保存失败'); }
  };
  const handleDeleteMemory = async (memId: number) => {
    Modal.confirm({ title: '确认删除', content: '删除此记忆后 Hermes 不会再使用它。确定删除？', onOk: async () => {
      await client.delete('/hermes-control/memory/' + memId);
      message.success('已删除');
      if (memoryData) fetchMemoriesForUser(memoryData.user_id);
      fetchMemoryStats();
    }});
  };

  // ─── Actions ───
  const handleDiagnose = async () => {
    setDiagnosing(true);
    try { const r=await client.post('/hermes-control/diagnose'); setDiagnoseResult(r.data); setDiagnoseOpen(true); }
    catch(e:any){message.error(e.response?.data?.detail||'诊断失败');}
    finally{setDiagnosing(false);}
  };
  const handleRepair = async () => {
    Modal.confirm({title:'确认执行自修复',content:'检查 Hermes 进程响应和数据库状态。不会修改系统配置。',onOk:async()=>{
      setRepairing(true);
      try { const r=await client.post('/hermes-control/repair'); setRepairResult(r.data); setRepairOpen(true); message.success(r.data.ok?'自修复完成':'部分检查未通过'); }
      catch(e:any){message.error(e.response?.data?.detail||'自修复失败');}
      finally{setRepairing(false);}
    }});
  };
  const handleKillTask = async (taskId: string) => {
    Modal.confirm({title:'确认终止任务',content:'确定要终止任务 '+taskId+' 吗？',okText:'终止',okType:'danger' as const,onOk:async()=>{
      try { await client.post('/hermes-control/tasks/kill',{task_id:taskId}); message.success('已终止'); fetchAll(); }
      catch(e:any){message.error(e.response?.data?.detail||'终止失败');}
    }});
  };
  const handlePriorityChange = async (bindingId: number, priority: string, dailyLimit: number) => {
    try { await client.put('/wecom/admin/bindings/'+bindingId+'/priority',null,{params:{priority,daily_limit:dailyLimit}}); message.success('已更新'); fetchWecomBindings(); }
    catch(e:any){message.error(e.response?.data?.detail||'更新失败');}
  };
  const handleResetDaily = async (bindingId: number, userName: string) => {
    Modal.confirm({title:'确认重置',content:'确定要重置 '+userName+' 的今日用量吗？',onOk:async()=>{
      try { const r=await client.post('/wecom/admin/bindings/'+bindingId+'/reset-daily'); message.success(r.data.message); fetchWecomBindings(); }
      catch(e:any){message.error(e.response?.data?.detail||'重置失败');}
    }});
  };
  const handleResetAllDaily = async () => {
    Modal.confirm({title:'确认一键重置',content:'确定要重置所有活跃用户的今日用量吗？',onOk:async()=>{
      try { const r=await client.post('/wecom/admin/bindings/reset-all-daily'); message.success(r.data.message); fetchWecomBindings(); }
      catch(e:any){message.error(e.response?.data?.detail||'重置失败');}
    }});
  };
  const handleTestWebhook = async () => { try { const r=await client.post('/wecom/test-webhook'); message.success(r.data.message||'已发送'); } catch(e:any){message.error(e.response?.data?.detail||'测试失败');} };
  const handleTestCallback = async () => { try { const r=await client.post('/wecom/test-callback'); message.success(r.data.message); } catch(e:any){message.error(e.response?.data?.detail||'测试失败');} };
  const handleReconnect = async () => { try { const r=await client.post('/wecom/admin/reconnect'); message.success(r.data.message); fetchWecomStatus(); } catch(e:any){message.error(e.response?.data?.detail||'重连失败');} };

  const hasActive = tasks && tasks.active_count > 0;
  const hermesOk = health?.ok && sysStatus?.hermes_online;

  return (
    <div style={{ paddingBottom: 32 }}>
      {/* Channel management tabs */}
      <Card style={{ ...cardStyle, background: solidBg }} bodyStyle={{ padding: isMobile ? 12 : 20 }}>
        <Tabs activeKey={activeTab} onChange={(key) => {
          setActiveTab(key);
          if (key === 'feishu') { fetchFeishuBots(); fetchFeishuBindings(); fetchFeishuStatus(); }
          if (key === 'feishu_reports') { fetchFeishuBots(); fetchReportSchedules(); }
          if (key === 'agents') { fetchFeishuBots(); fetchFeishuStatus(); }
        }} items={[
          // ── Tab 1: 企微监控 ──
          { key: 'wecom', label: <span><LinkOutlined /> 企微监控</span>, children: (<>
            <Card title={<Space><LinkOutlined /> 连接状态</Space>} extra={<Space><Button size="small" onClick={handleReconnect}>重连</Button><Button size="small" onClick={handleTestCallback}>测试长连接</Button><Button size="small" onClick={handleTestWebhook}>测试 Webhook</Button></Space>} style={{ ...cardStyle, background: solidBg }}>
              <Row gutter={[16, 16]}>
                <Col xs={12} sm={6}><Statistic title="连接" value={wecomStatus?.online ? '🟢 在线' : '🔴 离线'} /></Col>
                <Col xs={12} sm={6}><Statistic title="Bot ID" value={wecomStatus?.current_bot_id || '未配置'} valueStyle={{ fontSize: 12 }} /></Col>
                <Col xs={12} sm={6}><Statistic title="活跃绑定" value={wecomStatus?.active_bindings || 0} /></Col>
                <Col xs={12} sm={6}><Statistic title="今日消息" value={wecomStatus?.today_messages || 0} /></Col>
              </Row>
            </Card>

            <Card title={<Space><TeamOutlined /> 用户绑定管理</Space>} extra={<Space><Radio.Group value={bindingFilter} size="small" onChange={e => { setBindingFilter(e.target.value); fetchWecomBindings(e.target.value); }}><Radio.Button value="active">活跃</Radio.Button><Radio.Button value="archived">已归档</Radio.Button><Radio.Button value="all">全部</Radio.Button></Radio.Group><Button onClick={() => fetchWecomBindings()} size="small">刷新</Button><Button onClick={handleResetAllDaily} size="small" danger>一键重置</Button></Space>} style={{ ...cardStyle, background: solidBg, marginTop: 16 }}>
              <Table dataSource={wecomBindings} rowKey="id" size="small" pagination={{ pageSize: 10 }} locale={{ emptyText: <Empty description="暂无绑定用户" /> }}
                columns={[
                  { title: '系统用户', dataIndex: 'username', render: (t: string, r: WeComBindingRec) => <Space><Tag color="blue">{r.full_name || t}</Tag> @{t}</Space> },
                  { title: '企微用户', dataIndex: 'wecom_user_id', width: 160, render: (id: string) => <Text copyable={{ text: id }} style={{ fontSize: 12 }}>{id}</Text> },
                  { title: '优先级', dataIndex: 'priority', width: 120, render: (p: string, r: WeComBindingRec) => <Select value={p} size="small" style={{ width: 100 }} onChange={v => handlePriorityChange(r.id, v, r.daily_limit)}><Option value="high"><Tag color="red">高</Tag></Option><Option value="normal"><Tag color="gold">普通</Tag></Option><Option value="low"><Tag color="green">低</Tag></Option></Select> },
                  { title: '日限额/用量', dataIndex: 'messages_today', width: 150, render: (t: number, r: WeComBindingRec) => <Progress percent={r.daily_limit > 0 ? Math.round(t / r.daily_limit * 100) : 0} size="small" status={t >= r.daily_limit ? 'exception' : 'active'} format={() => t + '/' + r.daily_limit} /> },
                  { title: '状态', dataIndex: 'is_active', width: 70, render: (a: boolean) => <Tag color={a ? 'green' : 'red'}>{a ? '活跃' : '禁用'}</Tag> },
                  { title: '最后活跃', dataIndex: 'last_active', width: 110, render: (t: string) => t ? dayjs(t).format('MM-DD HH:mm') : '-' },
                  { title: '操作', key: 'actions', width: 80, render: (_: any, r: WeComBindingRec) => <Button type="link" size="small" danger onClick={() => handleResetDaily(r.id, r.full_name || r.username)}>重置</Button> },
                ]} />
            </Card>

            <Card title={<Space><MessageOutlined /> 消息通信日志</Space>} extra={<Space><Radio.Group value={bindingFilter} size="small" onChange={e => { setBindingFilter(e.target.value); setWecomMsgPage(1); fetchWecomMessages(1, msgFilterUser, e.target.value); }}><Radio.Button value="active">活跃</Radio.Button><Radio.Button value="archived">已归档</Radio.Button><Radio.Button value="all">全部</Radio.Button></Radio.Group><Input.Search placeholder="按用户筛选" allowClear style={{ width: 180 }} size="small" onSearch={v => { setMsgFilterUser(v); setWecomMsgPage(1); fetchWecomMessages(1, v); }} /><Button onClick={() => { setWecomMsgPage(1); fetchWecomMessages(1, msgFilterUser); }} size="small">刷新</Button></Space>} style={{ ...cardStyle, background: solidBg, marginTop: 16 }}>
              <Table dataSource={wecomMessages} rowKey="id" size="small" locale={{ emptyText: <Empty description="暂无消息记录" /> }} pagination={{ current: wecomMsgPage, total: wecomMsgTotal, pageSize: 50, onChange: p => { setWecomMsgPage(p); fetchWecomMessages(p, msgFilterUser); } }}
                columns={[
                  { title: '时间', dataIndex: 'created_at', width: 150, render: (t: string) => dayjs(t).format('MM-DD HH:mm:ss') },
                  { title: '方向', dataIndex: 'direction', width: 60, render: (d: string) => <Tag color={d === 'incoming' ? 'blue' : 'green'}>{d === 'incoming' ? '📥' : '📤'}</Tag> },
                  { title: '用户', dataIndex: 'username', width: 90 },
                  { title: '内容', dataIndex: 'content_preview', ellipsis: true },
                  { title: '类型', dataIndex: 'chat_type', width: 60, render: (t: string) => { const m: any = { single: '👤', group: '👥' }; return m[t] || t; } },
                ]} />
            </Card>
          </>)},

          // ── Tab 3: 人格管理 ──
          { key: 'persona', label: <span><UserOutlined /> 人格管理</span>, children: (<>
            <Card title={<Space><UserOutlined /> 用户人格管理</Space>} extra={<Button onClick={fetchPersonas} size="small" icon={<ReloadOutlined />}>刷新</Button>} style={{ ...cardStyle, background: solidBg }}>
              <Alert message="每个绑定的企业微信用户可以设置独立的 Hermes 人格。每 30 轮对话自动提取用户偏好。切换 Agent 时，所有对话上下文自动保存在同一用户下。" type="info" showIcon style={{ marginBottom: 12 }} />
              <Table dataSource={personaList} rowKey="binding_id" size="small" pagination={{ pageSize: 15 }} locale={{ emptyText: <Empty description="暂无绑定用户" /> }}
                columns={[
                  { title: '系统用户', render: (_: any, r: PersonaListItem) => <Space><Tag color="blue">{r.full_name || r.username}</Tag>@{r.username}</Space> },
                  { title: '企微用户', dataIndex: 'wecom_user_id', width: 150, render: (id: string) => <Text style={{ fontSize: 12 }}>{id || '—'}</Text> },
                  { title: '人格状态', key: 'persona', width: 160, render: (_: any, r: PersonaListItem) => r.has_persona ? <Space size={4}><Tag color="green">已配置</Tag><Tag color="blue">Agent: {r.persona!.agent_key}</Tag></Space> : <Tag color="default">未配置</Tag> },
                  { title: '操作', key: 'actions', width: 200, render: (_: any, r: PersonaListItem) => r.has_persona ? <Space size={0} direction="vertical"><Space size={4}><Button type="link" size="small" onClick={() => { setPersonaEditing(r); personaForm.setFieldsValue(r.persona!); setPersonaEditOpen(true); }}>编辑</Button><Button type="link" size="small" onClick={() => { setPersonaSkillsData(r.persona!); setPersonaSkillsModal(true); }}>Skills</Button><Button type="link" size="small" onClick={() => handleViewConversations(r.persona!)}>对话</Button></Space></Space> : <Button type="link" size="small" onClick={() => handleInitPersona(r.binding_id)}>初始化</Button> },
                ]} />
            </Card>

            {/* Persona Edit Modal */}
            <Modal title={'编辑人格 — ' + (personaEditing?.full_name || personaEditing?.username || '')} open={personaEditOpen} onCancel={() => setPersonaEditOpen(false)} onOk={handleSavePersona} width={600} destroyOnClose>
              <Form form={personaForm} layout="vertical">
                <Form.Item name="agent_key" label="路由 Agent" tooltip="选择该用户的路由 Agent。切换 Agent 时，所有对话上下文自动保存在同一用户下。"><Select placeholder="main (默认)" options={agentOptions} showSearch filterOption={(input, option) => String(option?.label ?? '').toLowerCase().includes(input.toLowerCase())} /></Form.Item>
                <Form.Item name="self_name" label="Hermes 自称"><Input placeholder="诚崽" /></Form.Item>
                <Form.Item name="user_title" label="对用户称呼"><Input placeholder="易总" /></Form.Item>
                <Form.Item name="capabilities" label="重点服务能力 (JSON数组)" tooltip='["招标分析","战略咨询","秘书助理"]'><TextArea rows={3} placeholder='["招标分析","战略咨询"]' /></Form.Item>
                <Form.Item name="custom_prompt" label="自定义 Prompt" tooltip="追加到系统 prompt 末尾"><TextArea rows={4} placeholder="例如：用户是常务副总，回复要突出战略高度" /></Form.Item>
              </Form>
            </Modal>

            {/* Skills Modal */}
            <Modal title="用户偏好 Skills" open={personaSkillsModal} onCancel={() => setPersonaSkillsModal(false)} footer={[<Button key="extract" type="primary" loading={personaSkillsExtracting} onClick={() => personaSkillsData && handleExtractSkills(personaSkillsData.id)}>重新提取</Button>, <Button key="close" onClick={() => setPersonaSkillsModal(false)}>关闭</Button>]} width={600}>
              {personaSkillsData ? <>
                <Descriptions size="small" column={2} style={{ marginBottom: 16 }}><Descriptions.Item label="Skill 版本">v{personaSkillsData.skill_version}</Descriptions.Item><Descriptions.Item label="下次自动提取">{30 - personaSkillsData.conversation_count_since_skill_update} 轮后</Descriptions.Item><Descriptions.Item label="总对话">{personaSkillsData.conversation_total} 轮</Descriptions.Item><Descriptions.Item label="Agent">{personaSkillsData.agent_key}</Descriptions.Item></Descriptions>
                <Divider>已提取 Skills</Divider>
                {(() => { try { const s = JSON.parse(personaSkillsData.extracted_skills || '[]'); return s.length === 0 ? <Empty description="暂无" /> : <List dataSource={s} renderItem={(sk: any) => <List.Item><List.Item.Meta title={<Space>{sk.name}<Tag color="blue">置信度 {(sk.confidence * 100).toFixed(0)}%</Tag></Space>} description={sk.content} /></List.Item>} />; } catch { return <Empty description="解析失败" />; } })()}
              </> : null}
            </Modal>

            {/* Conversation Modal — 点击展开详情 */}
            <Modal title={'对话历史 — ' + (personaSkillsData?.user_title || '用户')} open={personaConvModal} onCancel={() => setPersonaConvModal(false)} footer={<Button onClick={() => setPersonaConvModal(false)}>关闭</Button>} width={isMobile ? '96%' : 900}>
              {personaConvLoading ? <Spin /> : (
                <Table dataSource={personaConvData.conversations || []} rowKey="id" size="small" pagination={{ pageSize: 10 }}
                  columns={[
                    { title: '时间', dataIndex: 'created_at', width: 140, render: (t: string) => dayjs(t).format('MM-DD HH:mm') },
                    { title: 'Agent', dataIndex: 'agent_key', width: 100 },
                    { title: '用户消息', dataIndex: 'user_message', width: 180, ellipsis: true,
                      render: (v: string) => <a onClick={() => { setDetailTitle('用户消息'); setDetailContent(v); setDetailOpen(true); }}>{v}</a> },
                    { title: 'Hermes 回复', dataIndex: 'hermes_reply', width: 200, ellipsis: true,
                      render: (v: string) => <a onClick={() => { setDetailTitle('Hermes 回复'); setDetailContent(v); setDetailOpen(true); }}>{v}</a> },
                  ]} />
              )}
            </Modal>

            {/* Detail Modal — 完整内容展示 */}
            <Modal title={detailTitle} open={detailOpen} onCancel={() => { setDetailOpen(false); setDetailContent(''); }}
              footer={<Button onClick={() => { setDetailOpen(false); setDetailContent(''); }}>关闭</Button>}
              width={isMobile ? '96%' : 800}
            >
              <div style={{ maxHeight: '70vh', overflow: 'auto', whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: 14, lineHeight: 1.8, padding: 8 }}>
                {detailContent || '(空)'}
              </div>
            </Modal>
          </>)},

          // ── Tab 4: 用量统计 ──
          { key: 'usage', label: <span><BarChartOutlined /> 用量统计</span>, children: (
            <Row gutter={[16, 16]}>
              <Col xs={24} xl={16}>
                <Card title={<Space><BarChartOutlined /> 今日用量 {usage && <Tag>{usage.date}</Tag>}</Space>} style={{ ...cardStyle, background: solidBg }}>
                  {usage && <>
                    <Row gutter={[16, 16]} style={{ marginBottom: 16 }}>
                      <Col span={8}><Statistic title="企微消息" value={usage.total_messages} suffix="条" /></Col>
                      <Col span={8}><Statistic title="AI Token" value={usage.total_tokens.toLocaleString()} suffix="Token" valueStyle={{ color: usage.total_tokens > 0 ? '#3b82f6' : '#8c8c8c' }} /></Col>
                      <Col span={8}><Statistic title="成本" value={usage.total_cost.toFixed(2)} prefix="¥" /></Col>
                    </Row>
                    {usage.token_users.length > 0 && <><Divider>按用户统计</Divider><Table dataSource={usage.token_users} rowKey="name" size="small" pagination={false} columns={[{ title: '用户', dataIndex: 'name' }, { title: 'Token', dataIndex: 'tokens', render: (v: number) => v.toLocaleString() }, { title: '调用次数', dataIndex: 'count' }]} /></>}
                    {usage.total_tokens === 0 && <Alert message="今日暂无 Token 用量记录" type="info" showIcon />}
                  </>}
                </Card>
              </Col>
              <Col xs={24} xl={8}>
                <Card title={<Space><TeamOutlined /> 企微用量明细 ({usage?.bindings?.length || 0} 人)</Space>} style={{ ...cardStyle, background: solidBg }}>
                  {usage && usage.bindings.length > 0 ? <Table dataSource={usage.bindings.slice(0, 15)} rowKey="name" size="small" pagination={false} columns={[{ title: '用户', dataIndex: 'name', ellipsis: true }, { title: '用量', key: 'u', width: 120, render: (_: any, r: any) => <Progress percent={r.daily_limit > 0 ? Math.round(r.messages_today / r.daily_limit * 100) : 0} size="small" status={r.messages_today >= r.daily_limit ? 'exception' : 'active'} format={() => r.messages_today + '/' + r.daily_limit} /> }, { title: '优先级', dataIndex: 'priority', width: 60, render: (v: string) => <Tag color={v === 'high' ? 'red' : v === 'normal' ? 'gold' : 'green'}>{v}</Tag> }]} /> : <Empty description="暂无活跃绑定" image={Empty.PRESENTED_IMAGE_SIMPLE} />}
                </Card>
                <Card title={<Space><DatabaseOutlined /> 知识库 {kbStats && <Tag color="blue">{kbStats.total} 条</Tag>}</Space>} style={{ ...cardStyle, background: solidBg, marginTop: 16 }}>
                  {kbStats && <Table dataSource={kbStats.by_category} rowKey="category" size="small" pagination={false} columns={[{ title: '分类', dataIndex: 'category' }, { title: '数量', dataIndex: 'count', width: 80, align: 'right' as const, render: (v: number) => <Text strong>{v}</Text> }]} />}
                </Card>
              </Col>
            </Row>
          )},

          // ── Tab 5: Agent管理 ──
          { key: 'agents', label: <span><RobotOutlined /> Agent管理</span>, children: (
            <>
              <Card title="Agent 管理" variant="borderless" style={{ borderRadius: 12, marginBottom: 16 }}>
                <AgentManagement />
              </Card>
              <Card title="飞书连接状态" variant="borderless" size="small" style={{ borderRadius: 12 }}>
                {feishuBots.length === 0 ? (
                  <Empty description="暂无飞书 Bot 配置，请在「飞书通道」Tab 中添加" />
                ) : (
                  <Table dataSource={feishuBots} rowKey="id" size="small" pagination={false}
                    columns={[
                      { title: 'Agent Key', dataIndex: 'agent_key', key: 'agent_key', render: (v: string) => <Tag color="purple">{v}</Tag> },
                      { title: 'Bot 名称', dataIndex: 'bot_name', key: 'bot_name' },
                      { title: '飞书连接', dataIndex: 'is_connected', key: 'is_connected',
                        render: (v: boolean) => v ? <Tag color="green">已连接</Tag> : <Tag color="red">未连接</Tag> },
                    ]}
                  />
                )}
              </Card>
            </>
          )},

          // ── Tab 6: 飞书通道 ──
          { key: 'feishu', label: <span><LinkOutlined /> 飞书通道</span>, children: (
            <>
              {/* Agent 运行面板 */}
              {Object.keys(feishuAgentStats).length === 0 && feishuBots.length === 0 ? (
                <Empty description="暂无飞书 Bot 配置，点击下方按钮添加" style={{ padding: 40 }}>
                  <Button type="primary" onClick={() => { setFeishuBotEditing(null); feishuBotForm.resetFields(); setFeishuBotModalOpen(true); }}>添加 Bot</Button>
                </Empty>
              ) : (
                <>
                  {/* Bot 状态卡片 */}
                  <Row gutter={16} style={{ marginBottom: 16 }}>
                    {(feishuBots.length > 0 ? feishuBots : Object.values(feishuAgentStats).filter((s: any) => s.app_id)).map((bot: any) => {
                      const stats = feishuAgentStats[bot.agent_key] || {};
                      const connected = bot.is_connected !== undefined ? bot.is_connected : stats.is_connected;
                      return (
                        <Col span={24} key={bot.agent_key || bot.id} style={{ marginBottom: 16 }}>
                          <Card
                            size="small"
                            style={{
                              borderRadius: 12,
                              borderLeft: connected ? '4px solid #52c41a' : '4px solid #ff4d4f',
                              background: connected ? 'linear-gradient(135deg, #f6ffed 0%, #fff 100%)' : 'linear-gradient(135deg, #fff2f0 0%, #fff 100%)',
                            }}
                            title={
                              <Space>
                                <Badge status={connected ? 'success' : 'error'} />
                                <Text strong style={{ fontSize: 16 }}>{bot.bot_name}</Text>
                                <Tag color="purple">@{bot.agent_key}</Tag>
                                {connected ? <Tag color="green">在线</Tag> : <Tag color="red">离线</Tag>}
                              </Space>
                            }
                            extra={
                              <Space>
                                <Button size="small" icon={<ReloadOutlined />} onClick={() => { fetchFeishuStatus(); fetchFeishuConversations(); }}>刷新</Button>
                                <Button size="small" onClick={() => { setFeishuBotEditing(bot); feishuBotForm.setFieldsValue(bot); setFeishuBotModalOpen(true); }}>编辑</Button>
                              </Space>
                            }
                          >
                            <Row gutter={[16, 8]}>
                              <Col xs={24} sm={12} md={6}>
                                <Statistic title="今日对话" value={stats.recent_conversations || 0}
                                  suffix={<Text type="secondary" style={{ fontSize: 12 }}>/ 累计 {stats.total_conversations || 0}</Text>}
                                  valueStyle={{ fontSize: 24, color: (stats.recent_conversations || 0) > 0 ? '#1677ff' : '#999' }} />
                              </Col>
                              <Col xs={24} sm={12} md={6}>
                                <Statistic title="活跃用户" value={stats.active_users || 0}
                                  valueStyle={{ fontSize: 24 }} />
                              </Col>
                              <Col xs={24} sm={12} md={6}>
                                <Statistic title="连接时长" value={
                                  connected && stats.connected_since
                                    ? dayjs().diff(dayjs(stats.connected_since), 'minute')
                                    : 0
                                } suffix="分钟" valueStyle={{ fontSize: 24, color: connected ? '#52c41a' : '#999' }} />
                              </Col>
                              <Col xs={24} sm={12} md={6}>
                                <Statistic title="最后消息" value={
                                  stats.last_message_at
                                    ? dayjs(stats.last_message_at).format('HH:mm:ss')
                                    : '—'
                                } suffix="" valueStyle={{ fontSize: 20 }} />
                              </Col>
                            </Row>
                            <Divider style={{ margin: '8px 0' }} />
                            <Row gutter={16}>
                              <Col span={12}>
                                <Text type="secondary" style={{ fontSize: 12 }}>
                                  {stats.last_message_preview
                                    ? '最后消息: "' + stats.last_message_preview + '"'
                                    : '暂无消息记录'}
                                </Text>
                              </Col>
                              <Col span={12} style={{ textAlign: 'right' }}>
                                <Space size="small">
                                  <Text type="secondary" style={{ fontSize: 11 }}>
                                    上下文: 按 Agent 隔离 · 20轮历史 · 飞书原生文件
                                  </Text>
                                  <Button type="link" size="small" onClick={() => { setFeishuDetailModal(bot.agent_key); fetchFeishuConversations(); }}>
                                    查看对话日志
                                  </Button>
                                </Space>
                              </Col>
                            </Row>
                          </Card>
                        </Col>
                      );
                    })}
                  </Row>

                  {/* 网关控制 */}
                  <Card size="small" style={{ borderRadius: 12, marginBottom: 16 }}>
                    <Row gutter={16} align="middle">
                      <Col span={6}>
                        <Statistic title="已配置" value={feishuStatus?.configured_bots || 0} suffix="个 Bot" />
                      </Col>
                      <Col span={6}>
                        <Statistic title="已连接" value={feishuStatus?.connected_bots || 0}
                          valueStyle={{ color: (feishuStatus?.connected_bots || 0) > 0 ? '#3f8600' : '#cf1322' }} suffix="个" />
                      </Col>
                      <Col span={6}>
                        <Space>
                          <Button type="primary" onClick={() => { setFeishuBotEditing(null); feishuBotForm.resetFields(); setFeishuBotModalOpen(true); }} icon={<PlusOutlined />}>添加 Bot</Button>
                        </Space>
                      </Col>
                      <Col span={6} style={{ textAlign: 'right' }}>
                        <Button onClick={handleRestartFeishuGateway} icon={<ReloadOutlined />}>重启网关</Button>
                      </Col>
                    </Row>
                  </Card>
                </>
              )}

              {/* Bot CRUD Table (compact, for editing/deleting) */}
              {feishuBots.length > 0 && (
                <Card title="Bot 配置列表" variant="borderless" size="small" style={{ borderRadius: 12, marginBottom: 16 }}>
                  <Table dataSource={feishuBots} rowKey="id" size="small" pagination={false}
                    columns={[
                      { title: 'Bot', dataIndex: 'bot_name', width: 100 },
                      { title: 'Agent', dataIndex: 'agent_key', width: 140, render: (v: string) => <Tag>{v}</Tag> },
                      { title: 'App ID', dataIndex: 'app_id', ellipsis: true },
                      { title: '状态', dataIndex: 'is_connected', width: 80,
                        render: (v: boolean) => v ? <Tag color="green">在线</Tag> : <Tag color="red">离线</Tag> },
                      { title: '操作', width: 120,
                        render: (_: any, r: FeishuBotConfig) => (
                          <Space>
                            <Button size="small" onClick={() => { setFeishuBotEditing(r); feishuBotForm.setFieldsValue(r); setFeishuBotModalOpen(true); }}>编辑</Button>
                            <Button size="small" danger onClick={() => handleDeleteFeishuBot(r.id, r.bot_name)}>删除</Button>
                          </Space>
                        )},
                    ]}
                  />
                </Card>
              )}

              {/* 飞书用户标签 */}
                <Card title="飞书用户标签" variant="borderless" size="small" style={{ borderRadius: 12, marginBottom: 16 }}
                  extra={
                    <Space>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        用户首次发消息自动记录 · 可在人员管理中绑定系统账号
                      </Text>
                      <Button size="small" icon={<ReloadOutlined />} onClick={fetchFeishuBindings}>刷新</Button>
                    </Space>
                  }>
                  <Table dataSource={feishuBindings} rowKey="id" size="small" pagination={false} locale={{ emptyText: '暂无飞书用户 · 用户首次向Bot发送消息后自动出现' }}
                    columns={[
                      { title: 'Union ID', dataIndex: 'feishu_union_id', key: 'union_id', width: 280,
                        render: (v: string) => <Text copyable code style={{ fontSize: 11 }}>{v}</Text> },
                      { title: '飞书名称', dataIndex: 'feishu_name', key: 'name', width: 100 },
                      { title: '绑定系统用户', dataIndex: 'system_username', key: 'sys_user', width: 120,
                        render: (v: string) => v ? <Tag color="blue">{v}</Tag> : <Tag color="orange">未绑定</Tag> },
                      { title: '首次出现', dataIndex: 'created_at', key: 'created', width: 150,
                        render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '-' },
                      { title: '操作', key: 'actions', width: 80,
                        render: (_: any, r: FeishuUserBindingItem) => (
                          <Button size="small" onClick={() => handleBindFeishuUser(r.id)}
                            disabled={!!r.system_user_id}>
                            {r.system_user_id ? '已绑定' : '绑定'}
                          </Button>
                        )},
                    ]}
                  />
                </Card>

              {/* 对话日志 Modal */}
              <Modal title="飞书对话日志（最近 20 条）" open={!!feishuDetailModal}
                onCancel={() => setFeishuDetailModal('')} footer={null} width={800}>
                <Table dataSource={feishuConversations} rowKey="id" size="small" pagination={false}
                  columns={[
                    { title: '时间', dataIndex: 'created_at', width: 150,
                      render: (v: string) => v ? new Date(v).toLocaleString('zh-CN') : '-' },
                    { title: '用户', dataIndex: 'username', width: 80 },
                    { title: 'Agent', dataIndex: 'agent_key', width: 100, render: (v: string) => <Tag>{v}</Tag> },
                    { title: '用户消息', dataIndex: 'user_message', ellipsis: true },
                    { title: '回复', dataIndex: 'hermes_reply', ellipsis: true,
                      render: (v: string) => v ? v.substring(0, 80) + (v.length > 80 ? '...' : '') : '' },
                  ]}
                />
              </Modal>

              {/* Bot create/edit modal */}
              <Modal title={feishuBotEditing ? '编辑 Bot' : '添加 Bot'} open={feishuBotModalOpen}
                onOk={handleSaveFeishuBot} onCancel={() => setFeishuBotModalOpen(false)}>
                <Form form={feishuBotForm} layout="vertical">
                  <Form.Item name="bot_name" label="Bot 显示名称" rules={[{ required: true }]}>
                    <Input placeholder="知识顾问" />
                  </Form.Item>
                  <Form.Item name="agent_key" label="Agent 角色" rules={[{ required: true }]}>
                    <Select>
                      <Option value="orchestrator">协调中枢</Option>
                      <Option value="knowledge_consultant">知识顾问</Option>
                      
                      <Option value="project_assistant">项目助理 (PMBOK)</Option>
                      <Option value="admin">管理员 Agent</Option>
                      
                      <Option value="consulting_engineer">咨询工程师</Option>
                      <Option value="cost_analyst">投资测算师</Option>
                      <Option value="market_advisor">市场顾问</Option>
                      <Option value="executive_secretary">执行秘书</Option>
                      <Option value="social_media_manager">新媒体运营师</Option>
                      
                      <Option value="orchestrator">协调中枢</Option>
                      
                    </Select>
                  </Form.Item>
                  <Form.Item name="app_id" label="App ID" rules={[{ required: true }]}>
                    <Input placeholder="cli_xxxxxxxx" />
                  </Form.Item>
                  <Form.Item name="app_secret" label="App Secret" rules={[{ required: true }]}>
                    <Input.Password placeholder="飞书应用 Secret" />
                  </Form.Item>
                  <Form.Item name="is_enabled" label="启用" valuePropName="checked">
                    <Switch />
                  </Form.Item>
                </Form>
              </Modal>
            </>
          )},

          // ── Tab: 报表推送 (Phase 1) ──
          { key: 'feishu_reports', label: <span><BarChartOutlined /> 报表推送</span>, children: (
            <>
              {reportSchedules.length === 0 ? (
                <Empty description="暂无报表调度，点击下方按钮创建" style={{ padding: 40 }}>
                  <Button type="primary" onClick={() => {
                    setReportEditing(null); reportForm.resetFields(); setReportModalOpen(true);
                  }}>创建报表调度</Button>
                </Empty>
              ) : (
                <>
                  <Card size="small" style={{ borderRadius: 12, marginBottom: 16 }}>
                    <Row gutter={16} align="middle">
                      <Col span={6}><Statistic title="调度总数" value={reportSchedules.length} suffix="个" /></Col>
                      <Col span={6}><Statistic title="已启用" value={reportSchedules.filter(r => r.is_enabled).length}
                        valueStyle={{ color: '#3f8600' }} /></Col>
                      <Col span={6}>
                        <Button type="primary" icon={<PlusOutlined />} onClick={() => {
                          setReportEditing(null); reportForm.resetFields(); setReportModalOpen(true);
                        }}>创建报表调度</Button>
                      </Col>
                      <Col span={6} style={{ textAlign: 'right' }}>
                        <Button icon={<ReloadOutlined />} onClick={fetchReportSchedules}>刷新</Button>
                      </Col>
                    </Row>
                  </Card>

                  <Table dataSource={reportSchedules} rowKey="id" size="small"
                    columns={[
                      { title: '报表类型', dataIndex: 'report_type', width: 100,
                        render: (v: string) => <Tag color={v === 'alert' ? 'red' : 'blue'}>{REPORT_LABELS[v] || v}</Tag> },
                      { title: 'Cron', dataIndex: 'cron_expression', width: 130, render: (v: string) => <Text code>{v}</Text> },
                      { title: 'Bot ID', dataIndex: 'bot_id', width: 70 },
                      { title: '目标群数', dataIndex: 'target_chat_ids', width: 80,
                        render: (v: string) => { try { return JSON.parse(v).length; } catch { return 0; } } },
                      { title: '状态', dataIndex: 'is_enabled', width: 70,
                        render: (v: boolean) => v ? <Tag color="green">启用</Tag> : <Tag color="default">停用</Tag> },
                      { title: '最后发送', dataIndex: 'last_sent_at', width: 150,
                        render: (v: string | null) => v ? dayjs(v).format('MM-DD HH:mm:ss') : '从未' },
                      { title: '错误', dataIndex: 'last_error', ellipsis: true, width: 120,
                        render: (v: string) => v ? <Text type="danger" style={{ fontSize: 11 }}>{v}</Text> : <Text type="secondary">—</Text> },
                      { title: '操作', width: 220,
                        render: (_: unknown, r: FeishuReportScheduleItem) => (
                          <Space size={4}>
                            <Button type="link" size="small"
                              onClick={() => { setReportEditing(r); reportForm.setFieldsValue({ ...r, target_chat_ids: (() => { try { return JSON.parse(r.target_chat_ids); } catch { return []; } })() }); setReportModalOpen(true); }}>
                              编辑</Button>
                            <Button type="link" size="small"
                              loading={reportSending === r.id}
                              onClick={() => handleSendNow(r.id)}>
                              立即发送</Button>
                            <Button type="link" size="small" danger
                              onClick={() => handleDeleteReport(r.id, r.report_type)}>删除</Button>
                          </Space>
                        ),
                      },
                    ]} />
                </>
              )}

              {/* 创建/编辑调度 Modal */}
              <Modal title={reportEditing ? '编辑报表调度' : '创建报表调度'}
                open={reportModalOpen} onOk={handleSaveReport}
                onCancel={() => setReportModalOpen(false)} width={520} destroyOnClose>
                <Form form={reportForm} layout="vertical">
                  <Form.Item name="bot_id" label="推送 Bot" rules={[{ required: true, message: '请选择 Bot' }]}>
                    <Select placeholder="选择飞书 Bot">
                      {feishuBots.map(b => (
                        <Option key={b.id} value={b.id}>{b.bot_name} (@{b.agent_key})</Option>
                      ))}
                    </Select>
                  </Form.Item>
                  <Form.Item name="report_type" label="报表类型" rules={[{ required: true }]}>
                    <Select placeholder="选择报表类型">
                      <Option value="daily">📊 日报 — 每日系统使用统计</Option>
                      <Option value="weekly">📈 周报 — 每周趋势与环比</Option>
                      <Option value="token">🪙 Token 用量 — 按 Agent 分布报告</Option>
                      <Option value="alert">🚨 告警 — Token 超预算实时通知</Option>
                    </Select>
                  </Form.Item>
                  <Form.Item name="cron_expression" label="推送时间 (cron)" rules={[{ required: true }]}>
                    <Select placeholder="选择推送频率" showSearch>
                      {CRON_PRESETS.map(p => (
                        <Option key={p.value} value={p.value}>{p.label} ({p.value})</Option>
                      ))}
                    </Select>
                  </Form.Item>
                  <Form.Item name="target_chat_ids" label="目标群 chat_id"
                    tooltip="飞书群的 chat_id（oc_ 开头）。输入后回车添加，可多个。">
                    <Select mode="tags" placeholder="输入 chat_id 后回车" />
                  </Form.Item>
                </Form>
              </Modal>
            </>
          )},

          // ── Tab 7: 记忆管理 ──
          { key: 'memory', label: <span><DatabaseOutlined /> 记忆演化</span>, children: (
            <Row gutter={[16, 16]}>
              <Col xs={24} xl={8}>
                <Card title={<Space><DatabaseOutlined /> 记忆统计</Space>} size="small" style={{ ...cardStyle, background: solidBg }}>
                  {memoryStats ? (
                    <Descriptions column={1} size="small">
                      <Descriptions.Item label="总记忆数">{memoryStats.total_memories}</Descriptions.Item>
                      <Descriptions.Item label="有记忆的用户">{memoryStats.users_with_memory}</Descriptions.Item>
                      <Descriptions.Item label="高置信度(>=0.7)">{memoryStats.high_confidence}</Descriptions.Item>
                      <Descriptions.Item label="来源分布">
                        {Object.entries(memoryStats.by_source).map(([k,v]) => <Tag key={k}>{k}: {v}</Tag>)}
                      </Descriptions.Item>
                    </Descriptions>
                  ) : <Button onClick={fetchMemoryStats} size="small">加载统计</Button>}
                </Card>
              </Col>
              <Col xs={24} xl={16}>
                <Card title={<Space><SearchOutlined /> 按用户查看</Space>}
                  extra={
                    <Input.Search placeholder="输入用户ID" size="small" style={{ width: 160 }}
                      onSearch={v => { const n=parseInt(v); if(n>0) fetchMemoriesForUser(n); }}
                      onChange={e => setMemorySearchUser(e.target.value)} />
                  } style={{ ...cardStyle, background: solidBg }}>
                  {memoryData ? (
                    <>
                      <Descriptions size="small" column={3} style={{ marginBottom: 12 }}>
                        <Descriptions.Item label="用户">{memoryData.full_name}</Descriptions.Item>
                        <Descriptions.Item label="记忆数">{memoryData.count}</Descriptions.Item>
                        <Descriptions.Item label="ID">{memoryData.user_id}</Descriptions.Item>
                      </Descriptions>
                      <Table dataSource={memoryData.memories} rowKey="id" size="small" pagination={{ pageSize: 10 }}
                        columns={[
                          { title: 'Key', dataIndex: 'key', width: 110 },
                          { title: 'Value', dataIndex: 'value', width: 180 },
                          { title: '置信度', dataIndex: 'confidence', width: 80,
                            render: (v: number) => <Tag color={v>=0.7?'green':v>=0.4?'gold':'default'}>{(v*100).toFixed(0)}%</Tag> },
                          { title: '分类', dataIndex: 'category', width: 90 },
                          { title: '来源', dataIndex: 'source', width: 90,
                            render: (v: string) => <Tag>{v==='mcp_tool'?'Hermes MCP':v==='admin'?'管理员':v==='user_correction'?'用户纠正':'自动推断'}</Tag> },
                          { title: '操作', width: 100,
                            render: (_: any, r: MemoryItemRec) => (
                              <Space size={4}>
                                <Button type="link" size="small" onClick={() => {
                                  setMemoryEditing(r); memForm.setFieldsValue(r); setMemoryEditOpen(true);
                                }}>编辑</Button>
                                <Button type="link" size="small" danger onClick={() => handleDeleteMemory(r.id)}>删除</Button>
                              </Space>
                            )},
                        ]} />
                      <Divider style={{ margin: '8px 0' }} />
                      <Text type="secondary" style={{ fontSize: 11 }}>
                        Hermes 在对话中自动提取并保存偏好（标记为"自动推断"）。
                        通过 MCP save_user_memory 工具保存的标记为"Hermes MCP"。
                        管理员可编辑或删除记忆，系统下次对话时自动生效。
                      </Text>
                    </>
                  ) : <Empty description="输入用户ID查看其演化记忆" />}
                </Card>
              </Col>
            </Row>
          )},
        ]} />
      </Card>

      {/* Memory Edit Modal */}
      <Modal title="编辑记忆" open={memoryEditOpen} onCancel={() => setMemoryEditOpen(false)} onOk={handleSaveMemory} width={500}>
        <Form form={memForm} layout="vertical">
          <Form.Item name="key" label="Key" rules={[{ required: true }]}>
            <Input placeholder="reply_style" />
          </Form.Item>
          <Form.Item name="value" label="Value" rules={[{ required: true }]}>
            <Input placeholder="用户偏好简洁回复" />
          </Form.Item>
          <Form.Item name="confidence" label="置信度 (0-1)">
            <Input type="number" min={0} max={1} step={0.1} />
          </Form.Item>
          <Form.Item name="category" label="分类">
            <Select>
              <Option value="preference">偏好 (preference)</Option>
              <Option value="habit">习惯 (habit)</Option>
              <Option value="fact">事实 (fact)</Option>
              <Option value="instruction">指令 (instruction)</Option>
            </Select>
          </Form.Item>
        </Form>
      </Modal>

      {/* Diagnose Modal */}
      <Modal title="Hermes 自诊断报告" open={diagnoseOpen} onCancel={() => setDiagnoseOpen(false)} footer={<Button onClick={() => setDiagnoseOpen(false)}>关闭</Button>} width={640}>
        {diagnoseResult && <Space direction="vertical" size={16} style={{ width: '100%' }}><Alert type={diagnoseResult.ok ? 'success' : 'warning'} message={diagnoseResult.ok ? '所有检查通过' : '部分检查未通过'} description={diagnoseResult.recommendation} showIcon /><Table dataSource={diagnoseResult.checks} rowKey="name" size="small" pagination={false} columns={[{ title: '检查项', dataIndex: 'name', width: 100 }, { title: '结果', dataIndex: 'ok', width: 60, render: (v: boolean) => v ? <CheckCircleOutlined style={{ color: '#52c41a' }} /> : <CloseCircleOutlined style={{ color: '#ff4d4f' }} /> }, { title: '详情', dataIndex: 'detail' }]} /></Space>}
      </Modal>

      {/* Repair Modal */}
      <Modal title="Hermes 自修复结果" open={repairOpen} onCancel={() => setRepairOpen(false)} footer={<Button onClick={() => setRepairOpen(false)}>关闭</Button>} width={640}>
        {repairResult && <Space direction="vertical" size={16} style={{ width: '100%' }}><Alert type={repairResult.ok ? 'success' : 'warning'} message={repairResult.message} showIcon />{repairResult.recovery_cmd && <Alert type="error" message={<Text code copyable>{repairResult.recovery_cmd}</Text>} />}<Table dataSource={repairResult.results} rowKey="step" size="small" pagination={false} columns={[{ title: '步骤', dataIndex: 'step', width: 100 }, { title: '结果', dataIndex: 'ok', width: 60, render: (v: boolean) => v ? <CheckCircleOutlined style={{ color: '#52c41a' }} /> : <CloseCircleOutlined style={{ color: '#ff4d4f' }} /> }, { title: '详情', dataIndex: 'detail' }]} /></Space>}
      </Modal>
    </div>
  );
};

export default HermesControl;
