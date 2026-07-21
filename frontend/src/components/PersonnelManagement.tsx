import React, { useState, useEffect, useCallback } from 'react';
import {
  Table, Card, Button, Modal, Form, Input, InputNumber, Select, Tag,
  Space, Typography, message, Popconfirm, Drawer, List, Alert, Badge,
  AutoComplete,
} from 'antd';
import {
  UserOutlined, PlusOutlined, DeleteOutlined, EditOutlined,
  TrophyOutlined, TeamOutlined, ReloadOutlined, WarningOutlined,
  SyncOutlined, LinkOutlined,
} from '@ant-design/icons';
import client from '../api/client';
import type { PersonnelItem, AchievementItem, Project } from '../types';

const { Title, Text } = Typography;

const AGENT_OPTIONS = [
  { key: 'main', name: '协调中枢' }, { key: 'general_consulting', name: '通用咨询顾问' },
  { key: 'knowledge_consultant', name: '知识库顾问' }, { key: 'document_writer', name: '商务文书师' },
  { key: 'report_engine', name: '长篇报告引擎' }, { key: 'project_planner', name: '项目规划师' },
  { key: 'cost_analyst', name: '投资测算师' }, { key: 'risk_analysis', name: '风险评估师' },
  { key: 'resource_advisor', name: '资源规划顾问' }, { key: 'log_manager', name: '日志管理专员' },
  { key: 'visual_designer', name: '可视化设计师' }, { key: 'file_formatter', name: '文件格式师' },
];

const PersonnelManagement: React.FC = () => {
  const [personnel, setPersonnel] = useState<PersonnelItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [achievementDrawer, setAchievementDrawer] = useState<{pid: number; name: string} | null>(null);
  const [achievements, setAchievements] = useState<AchievementItem[]>([]);
  const [form] = Form.useForm();
  const [achForm] = Form.useForm();
  const [editingId, setEditingId] = useState<number | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [personStats, setPersonStats] = useState<Record<number, number>>({});
  const [consistency, setConsistency] = useState<{total_projects: number; mismatched_count: number; mismatched: any[]} | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [feishuUnbound, setFeishuUnbound] = useState<{id: number; feishu_union_id: string; feishu_name: string}[]>([]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await client.get<PersonnelItem[]>('/personnel/');
      const data = res.data || [];
      setPersonnel(data);
      const stats: Record<number, number> = {};
      for (const p of data) {
        try { const sr = await client.get(`/personnel/${p.id}/stats`); stats[p.id] = sr.data?.project_count || 0; }
        catch { stats[p.id] = 0; }
      }
      setPersonStats(stats);
    } catch { message.error('加载失败'); }
    setLoading(false);
  }, []);

  useEffect(() => { load(); checkConsistency(); fetchFeishuUnbound(); }, [load]);
  useEffect(() => { client.get<Project[]>('/projects').then(r => setProjects(r.data || [])).catch(() => {}); }, []);

  const fetchFeishuUnbound = async () => {
    try { const r = await client.get('/feishu/users/unbound'); setFeishuUnbound(r.data?.data || []); }
    catch { /* ignore */ }
  };

  const checkConsistency = async () => {
    try { const r = await client.get('/personnel/consistency-check'); setConsistency(r.data); }
    catch { /* ignore */ }
  };

  const syncUsers = async () => {
    setSyncing(true);
    try { const r = await client.post('/personnel/sync-from-users'); message.success(`同步完成：${r.data?.synced || 0} 名用户已关联`); load(); checkConsistency(); }
    catch { message.error('同步失败'); }
    setSyncing(false);
  };

  const openEdit = (item?: PersonnelItem) => {
    setEditingId(item?.id || null);
    if (item) {
      form.setFieldsValue({
        ...item,
        titles: item.titles ? JSON.parse(item.titles).join('、') : '',
        qualifications: item.qualifications ? JSON.parse(item.qualifications).join('、') : '',
      });
    } else form.resetFields();
    setEditOpen(true);
  };

  const handleSave = async (values: Record<string, unknown>) => {
    const payload = {
      ...values,
      titles: JSON.stringify(String(values.titles || '').split(/[、,，]/).map((s: string) => s.trim()).filter(Boolean)),
      qualifications: JSON.stringify(String(values.qualifications || '').split(/[、,，]/).map((s: string) => s.trim()).filter(Boolean)),
    };
    try {
      if (editingId) { await client.patch(`/personnel/${editingId}`, payload); message.success('已更新'); }
      else { await client.post('/personnel/', payload); message.success('已添加'); }
      setEditOpen(false); load();
    } catch { message.error('保存失败'); }
  };

  const handleDelete = async (id: number) => {
    try { await client.delete(`/personnel/${id}`); message.success('已删除'); load(); }
    catch { message.error('删除失败'); }
  };

  const openAchievements = async (pid: number, name: string) => {
    try { const r = await client.get<AchievementItem[]>(`/personnel/${pid}/achievements`); setAchievements(r.data || []); }
    catch { setAchievements([]); }
    setAchievementDrawer({ pid, name }); achForm.resetFields();
  };

  const addAchievement = async (vals: Record<string, unknown>) => {
    if (!achievementDrawer) return;
    try {
      await client.post(`/personnel/${achievementDrawer.pid}/achievements`, {
        project_name: vals.project_name, industry: vals.industry || '',
        overview: vals.overview || '', responsibility: vals.responsibility || '',
        system_project_id: vals.system_project_id || undefined,
      });
      message.success('已添加'); achForm.resetFields();
      openAchievements(achievementDrawer.pid, achievementDrawer.name);
    } catch (e: unknown) {
      const err = e as { response?: { data?: { detail?: string } } };
      message.error(err?.response?.data?.detail || '添加失败');
    }
  };

  const delAchievement = async (id: number) => {
    try { await client.delete(`/personnel/achievements/${id}`); message.success('已删除');
      if (achievementDrawer) openAchievements(achievementDrawer.pid, achievementDrawer.name); }
    catch { message.error('删除失败'); }
  };

  const columns = [
    { title: '姓名', dataIndex: 'name', key: 'name', width: 100 },
    { title: '年龄', dataIndex: 'age', key: 'age', width: 60 },
    { title: '性别', dataIndex: 'gender', key: 'gender', width: 60, render: (v: string) => v === 'male' ? '男' : v === 'female' ? '女' : '-' },
    { title: '飞书ID', dataIndex: 'feishu_union_id', key: 'feishu_union_id', width: 180, ellipsis: true,
      render: (v: string) => v ? <Text code style={{ fontSize: 11 }}>{v}</Text> : <Text type="secondary">—</Text> },
    { title: '职称', dataIndex: 'titles', key: 'titles', width: 220,
      render: (v: string) => { try { return JSON.parse(v || '[]').map((t: string) => <Tag key={t} color="blue" style={{marginBottom:2}}>{t}</Tag>); } catch { return '-'; } },
    },
    { title: '执业资格', dataIndex: 'qualifications', key: 'qualifications', width: 220,
      render: (v: string) => { try { return JSON.parse(v || '[]').map((t: string) => <Tag key={t} color="green" style={{marginBottom:2}}>{t}</Tag>); } catch { return '-'; } },
    },
    { title: '部门', dataIndex: 'department', key: 'department', width: 100 },
    { title: '参与项目', key: 'projects', width: 90,
      render: (_: unknown, r: PersonnelItem) => <Tag color="orange">{personStats[r.id] || 0} 个</Tag>,
    },
    { title: '智能体', dataIndex: 'agent_key', key: 'agent_key', width: 130,
      render: (v: string) => v ? <Tag color="purple">{AGENT_OPTIONS.find(a => a.key === v)?.name || v}</Tag> : '-',
    },
    { title: '状态', dataIndex: 'status', key: 'status', width: 70,
      render: (v: string) => <Tag color={v === '空闲' ? 'green' : v === '出差' ? 'orange' : 'blue'}>{v}</Tag>,
    },
    { title: '操作', key: 'actions', width: 160, render: (_: unknown, r: PersonnelItem) => (
      <Space>
        <Button size="small" icon={<EditOutlined />} onClick={() => openEdit(r)}>编辑</Button>
        <Button size="small" icon={<TrophyOutlined />} onClick={() => openAchievements(r.id, r.name)}>业绩</Button>
        <Popconfirm title="确定删除?" onConfirm={() => handleDelete(r.id)}>
          <Button size="small" danger icon={<DeleteOutlined />} />
        </Popconfirm>
      </Space>
    )},
  ];

  return (
    <div style={{ padding: '4px 0' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <Title level={3} style={{ margin: 0 }}><TeamOutlined style={{ marginRight: 10, color: '#3b82f6' }} />人员管理</Title>
        <Space>
          <Button icon={<SyncOutlined />} loading={syncing} onClick={syncUsers}>同步系统用户</Button>
          <Button icon={<WarningOutlined />} onClick={checkConsistency}>一致性检查</Button>
          <Button icon={<ReloadOutlined />} onClick={load}>刷新</Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => openEdit()}>添加人员</Button>
        </Space>
      </div>
      {consistency && consistency.mismatched_count > 0 && (
        <Alert type="warning" showIcon icon={<WarningOutlined />} closable
          message={`发现 ${consistency.mismatched_count} 个项目负责人信息不一致`}
          description={<div style={{maxHeight:120, overflow:'auto'}}>
            {consistency.mismatched.filter((m: any) => m.severity === 'high').slice(0, 5).map((m: any) => (
              <div key={m.id}>• <strong>{m.name}</strong>：{m.issue} {m.auto_fixed && <Tag color="green">已自动修复</Tag>}</div>
            ))}
          </div>}
          style={{ marginBottom: 16 }} />
      )}
      <Card><Table columns={columns} dataSource={personnel} rowKey="id" loading={loading} scroll={{ x: 1300 }} pagination={{ pageSize: 20 }} size="middle" /></Card>

      <Modal title={editingId ? '编辑人员' : '添加人员'} open={editOpen} onCancel={() => setEditOpen(false)} onOk={() => form.submit()} width={600}>
        <Form form={form} layout="vertical" onFinish={handleSave}>
          <Form.Item name="name" label="姓名" rules={[{ required: true }]}><Input /></Form.Item>
          <Space size={16}>
            <Form.Item name="age" label="年龄"><InputNumber min={18} max={80} /></Form.Item>
            <Form.Item name="gender" label="性别"><Select placeholder="选择" style={{ width: 100 }} allowClear>
              <Select.Option value="male">男</Select.Option><Select.Option value="female">女</Select.Option></Select></Form.Item>
          </Space>
          <Form.Item name="titles" label="职称（多填用顿号/逗号分隔）"><Input placeholder="高级工程师、注册结构工程师" /></Form.Item>
          <Form.Item name="qualifications" label="执业资格（多填用顿号/逗号分隔）"><Input placeholder="一级建造师、监理工程师" /></Form.Item>
          <Form.Item name="department" label="所属部门"><Input placeholder="工程咨询部" /></Form.Item>
          <Form.Item name="feishu_union_id" label="飞书绑定" tooltip="选择飞书用户进行绑定。绑定后该人员的消息将通过对应飞书账号识别。">
            <AutoComplete
              placeholder="选择飞书用户或手动输入 Union ID"
              style={{ maxWidth: 500 }}
              allowClear
              options={feishuUnbound.map(f => ({
                value: f.feishu_union_id,
                label: `${f.feishu_name} (${f.feishu_union_id.slice(-12)})`,
              }))}
              filterOption={(inputValue, option) =>
                (option?.value || '').toLowerCase().includes(inputValue.toLowerCase()) ||
                (option?.label || '').toLowerCase().includes(inputValue.toLowerCase())
              }
            />
          </Form.Item>
          <Form.Item name="agent_key" label="智能体绑定"><Select placeholder="选择对接Agent" allowClear>
            {AGENT_OPTIONS.map(a => <Select.Option key={a.key} value={a.key}>{a.name}</Select.Option>)}</Select></Form.Item>
          <Form.Item name="status" label="状态"><Select><Select.Option value="空闲">空闲</Select.Option><Select.Option value="出差">出差</Select.Option><Select.Option value="忙碌">忙碌</Select.Option></Select></Form.Item>
        </Form>
      </Modal>

      <Drawer title={`${achievementDrawer?.name || ''} — 业绩记录`} open={!!achievementDrawer} onClose={() => setAchievementDrawer(null)} width={500}>
        <Card size="small" title="添加业绩" style={{ marginBottom: 16 }}>
          <Form form={achForm} layout="vertical" onFinish={addAchievement}>
            <Form.Item name="project_name" label="项目名称" rules={[{ required: true }]}><Input /></Form.Item>
            <Form.Item name="system_project_id" label="关联系统项目（可选，自动填充）">
              <Select placeholder="选择系统项目" allowClear showSearch optionFilterProp="label">
                {projects.map(p => <Select.Option key={p.id} value={p.id} label={p.name}>{p.name}</Select.Option>)}</Select></Form.Item>
            <Form.Item name="industry" label="行业"><Input /></Form.Item>
            <Form.Item name="overview" label="项目概况"><Input.TextArea rows={2} /></Form.Item>
            <Form.Item name="responsibility" label="负责工作"><Input /></Form.Item>
            <Button type="primary" htmlType="submit" block icon={<PlusOutlined />}>添加业绩</Button>
          </Form>
        </Card>
        <List dataSource={achievements} renderItem={(a: AchievementItem) => (
          <List.Item actions={[<Popconfirm key="del" title="删除?" onConfirm={() => delAchievement(a.id)}><Button size="small" danger>删除</Button></Popconfirm>]}>
            <List.Item.Meta title={a.project_name}
              description={<>{a.industry && <Tag>{a.industry}</Tag>}{a.responsibility && <Tag color="blue">{a.responsibility}</Tag>}{a.overview && <Text type="secondary">{a.overview}</Text>}</>} />
          </List.Item>)} />
      </Drawer>
    </div>
  );
};

export default PersonnelManagement;
