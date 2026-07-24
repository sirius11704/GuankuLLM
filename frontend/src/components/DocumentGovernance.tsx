import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert, Button, Card, Descriptions, Empty, Form, Input, InputNumber, Modal,
  Select, Space, Statistic, Switch, Table, Tabs, Tag, Typography, Upload, message,
} from 'antd';
import {
  BarChartOutlined, FileAddOutlined, KeyOutlined, LinkOutlined,
  PlusOutlined, UploadOutlined,
} from '@ant-design/icons';
import client from '../api/client';

const { Text, Paragraph } = Typography;
const { TextArea } = Input;

type NumberLevel = 'company' | 'department' | 'project';

interface UserOption { id: number; full_name: string; department?: string; }
interface ProjectOption { id: number; name: string; }
interface DocumentNumber {
  id: number; code: string; name: string; level: NumberLevel; department?: string;
  project_id?: number; project_name?: string; description: string; is_active: boolean;
  is_department_open: boolean; granted_user_ids: number[];
}
interface FormatTemplate {
  id: number; name: string; file_type: string; config_json: string; description: string;
  is_active: boolean; scope_level: NumberLevel; department?: string; project_id?: number; project_name?: string;
  is_department_open: boolean; template_path?: string; original_filename?: string;
  auto_captured: boolean; usage_count: number; granted_user_ids: number[];
}
interface Statistics { total: number; by_number: Array<{ level: string; document_number: string; count: number }>; issues: Array<{ id: number; title: string; document_number: string; level: string; file_type: string; issued_at: string }>; }

const LEVEL_LABELS: Record<NumberLevel, string> = {
  company: '公司级', department: '部门级', project: '项目级',
};

const fileTypes = [
  { value: 'doc', label: 'DOC 文书' },
  { value: 'docx', label: 'DOCX 公文/文书' },
  { value: 'xls', label: 'XLS 表格' },
  { value: 'xlsx', label: 'XLSX 表格' },
  { value: 'html', label: 'HTML（PPT）' },
];

const responseList = (data: unknown): unknown[] => Array.isArray(data) ? data : [];

const DocumentGovernance: React.FC = () => {
  const [numbers, setNumbers] = useState<DocumentNumber[]>([]);
  const [formats, setFormats] = useState<FormatTemplate[]>([]);
  const [users, setUsers] = useState<UserOption[]>([]);
  const [projects, setProjects] = useState<ProjectOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [numberModal, setNumberModal] = useState(false);
  const [formatModal, setFormatModal] = useState(false);
  const [editingNumber, setEditingNumber] = useState<DocumentNumber | null>(null);
  const [editingFormat, setEditingFormat] = useState<FormatTemplate | null>(null);
  const [authorization, setAuthorization] = useState<{ kind: 'number' | 'format'; id: number; userIds: number[] } | null>(null);
  const [bindingNumber, setBindingNumber] = useState<DocumentNumber | null>(null);
  const [bindings, setBindings] = useState<Record<string, number>>({});
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [statistics, setStatistics] = useState<Statistics | null>(null);
  const [report, setReport] = useState<{ title: string; content: string } | null>(null);
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState<number | undefined>();
  const [numberForm] = Form.useForm();
  const [formatForm] = Form.useForm();

  const departments = useMemo(
    () => Array.from(new Set(users.map((item) => item.department).filter(Boolean))) as string[],
    [users],
  );

  const loadNumbers = useCallback(async () => {
    const res = await client.get('/document-governance/admin/numbers');
    setNumbers(res.data.data || []);
  }, []);

  const loadFormats = useCallback(async () => {
    const res = await client.get('/document-governance/admin/formats');
    setFormats(res.data.data || []);
  }, []);

  const loadReferenceData = useCallback(async () => {
    const [userRes, projectRes] = await Promise.allSettled([client.get('/users/'), client.get('/projects/')]);
    if (userRes.status === 'fulfilled') setUsers(responseList(userRes.value.data) as UserOption[]);
    if (projectRes.status === 'fulfilled') setProjects(responseList(projectRes.value.data) as ProjectOption[]);
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try { await Promise.all([loadNumbers(), loadFormats(), loadReferenceData()]); }
    catch { message.error('加载文号与格式库失败'); }
    finally { setLoading(false); }
  }, [loadFormats, loadNumbers, loadReferenceData]);

  const loadStatistics = useCallback(async () => {
    try {
      const response = await client.get('/document-governance/admin/statistics', { params: { year, month } });
      setStatistics(response.data.data);
    } catch { message.error('加载发文统计失败'); }
  }, [month, year]);

  useEffect(() => { loadAll(); }, [loadAll]);
  useEffect(() => { loadStatistics(); }, [loadStatistics]);

  const openNumberModal = (record?: DocumentNumber) => {
    setEditingNumber(record || null);
    numberForm.setFieldsValue(record || {
      level: 'company', is_department_open: true, is_active: true,
    });
    setNumberModal(true);
  };

  const saveNumber = async () => {
    try {
      const values = await numberForm.validateFields();
      if (editingNumber) await client.put(`/document-governance/admin/numbers/${editingNumber.id}`, values);
      else await client.post('/document-governance/admin/numbers', values);
      message.success(editingNumber ? '文号已更新' : '文号已登记');
      setNumberModal(false); numberForm.resetFields(); await loadNumbers();
    } catch (error: unknown) {
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      if (detail) message.error(detail);
    }
  };

  const saveFormat = async () => {
    try {
      const values = await formatForm.validateFields();
      if (values.config_json) JSON.parse(values.config_json);
      const response = editingFormat
        ? await client.put(`/document-governance/admin/formats/${editingFormat.id}`, values)
        : await client.post('/document-governance/admin/formats', values);
      const templateId = editingFormat?.id || response.data.data.id;
      if (uploadFile) {
        const body = new FormData(); body.append('file', uploadFile);
        await client.post(`/document-governance/admin/formats/${templateId}/upload`, body, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
      }
      message.success(editingFormat ? '格式已更新' : '格式已入库');
      setFormatModal(false); setUploadFile(null); formatForm.resetFields(); await loadFormats();
    } catch (error: unknown) {
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(detail || '保存失败：请检查格式配置 JSON');
    }
  };

  const openFormatModal = (record?: FormatTemplate) => {
    setEditingFormat(record || null); setUploadFile(null);
    formatForm.setFieldsValue(record || { file_type: 'docx', scope_level: 'company', is_department_open: true, is_active: true, config_json: '{}' });
    setFormatModal(true);
  };

  const saveAuthorizations = async (userIds: number[]) => {
    if (!authorization) return;
    const url = authorization.kind === 'number'
      ? `/document-governance/admin/numbers/${authorization.id}/authorizations`
      : `/document-governance/admin/formats/${authorization.id}/authorizations`;
    await client.put(url, { user_ids: userIds });
    message.success('单项授权已更新'); setAuthorization(null); await loadAll();
  };

  const openBinding = async (number: DocumentNumber) => {
    try {
      const response = await client.get(`/document-governance/admin/numbers/${number.id}/format-bindings`);
      const next: Record<string, number> = {};
      (response.data.data || []).forEach((item: { file_type: string; format_template_id: number }) => { next[item.file_type] = item.format_template_id; });
      setBindings(next); setBindingNumber(number);
    } catch { message.error('加载文号格式绑定失败'); }
  };

  const saveBindings = async () => {
    if (!bindingNumber) return;
    try {
      await Promise.all(Object.entries(bindings)
        .filter(([, templateId]) => Boolean(templateId))
        .map(([fileType, templateId]) => client.put(
          `/document-governance/admin/numbers/${bindingNumber.id}/format-bindings/${fileType}`,
          { format_template_id: templateId },
        )));
      message.success('文号格式绑定已保存'); setBindingNumber(null);
    } catch (error: unknown) {
      const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      message.error(detail || '保存绑定失败');
    }
  };

  const generateReport = async () => {
    try {
      const response = await client.get('/document-governance/admin/statistics/report', { params: { year, month } });
      setReport(response.data.data);
    } catch { message.error('生成统计报告失败'); }
  };

  const numberColumns = [
    { title: '文号', dataIndex: 'code', render: (value: string) => <Text strong>{value}</Text> },
    { title: '名称', dataIndex: 'name', ellipsis: true },
    { title: '级别', dataIndex: 'level', width: 90, render: (value: NumberLevel) => <Tag color="blue">{LEVEL_LABELS[value]}</Tag> },
    { title: '作用域', width: 180, render: (_: unknown, record: DocumentNumber) => record.project_name || record.department || '全公司' },
    { title: '部门全员', dataIndex: 'is_department_open', width: 95, render: (value: boolean, record: DocumentNumber) => record.level === 'department' ? (value ? <Tag color="green">开放</Tag> : <Tag>关闭</Tag>) : '—' },
    { title: '状态', dataIndex: 'is_active', width: 80, render: (value: boolean) => value ? <Tag color="green">启用</Tag> : <Tag>停用</Tag> },
    {
      title: '操作', width: 280, render: (_: unknown, record: DocumentNumber) => (
        <Space size={0} wrap>
          <Button type="link" size="small" onClick={() => openNumberModal(record)}>编辑</Button>
          <Button type="link" size="small" icon={<KeyOutlined />} onClick={() => setAuthorization({ kind: 'number', id: record.id, userIds: record.granted_user_ids || [] })}>授权</Button>
          <Button type="link" size="small" icon={<LinkOutlined />} onClick={() => openBinding(record)}>绑定格式</Button>
        </Space>
      ),
    },
  ];

  const formatColumns = [
    { title: '格式名称', dataIndex: 'name', ellipsis: true, render: (value: string, record: FormatTemplate) => <Space><Text strong>{value}</Text>{record.auto_captured && <Tag color="gold">执行秘书补齐</Tag>}</Space> },
    { title: '类型', dataIndex: 'file_type', width: 100, render: (value: string) => <Tag>{value.toUpperCase()}</Tag> },
    { title: '模板文件', width: 170, render: (_: unknown, record: FormatTemplate) => record.original_filename || <Text type="secondary">未上传</Text> },
    { title: '作用域', width: 160, render: (_: unknown, record: FormatTemplate) => record.project_name || record.department || LEVEL_LABELS[record.scope_level] },
    { title: '使用次数', dataIndex: 'usage_count', width: 90 },
    {
      title: '操作', width: 160, render: (_: unknown, record: FormatTemplate) => (
        <Space size={0}>
          <Button type="link" size="small" onClick={() => openFormatModal(record)}>编辑</Button>
          <Button type="link" size="small" icon={<KeyOutlined />} onClick={() => setAuthorization({ kind: 'format', id: record.id, userIds: record.granted_user_ids || [] })}>授权</Button>
        </Space>
      ),
    },
  ];

  const tabItems = [
    {
      key: 'numbers', label: '文号登记与授权', children: <>
        <Alert showIcon type="info" style={{ marginBottom: 16 }} message="默认授权规则：公司领导使用公司级文号；部门人员使用本部门文号；已绑定项目的人员使用当前项目文号。管理员可通过部门全员开关和单项授权进行调整。" />
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
          <Text strong>发文文号</Text><Button type="primary" icon={<PlusOutlined />} onClick={() => openNumberModal()}>登记文号</Button>
        </div>
        <Table loading={loading} rowKey="id" columns={numberColumns} dataSource={numbers} scroll={{ x: 900 }} locale={{ emptyText: <Empty description="暂无已登记文号" /> }} />
      </>,
    },
    {
      key: 'formats', label: '格式管理', children: <>
        <Alert showIcon type="info" style={{ marginBottom: 16 }} message="格式库文件由管理员维护。执行秘书只可使用文号已绑定的格式；未绑定时会补齐格式并自动存入本库，供管理员审核和选择。" />
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 16 }}>
          <Text strong>格式库</Text><Button type="primary" icon={<FileAddOutlined />} onClick={() => openFormatModal()}>录入格式</Button>
        </div>
        <Table loading={loading} rowKey="id" columns={formatColumns} dataSource={formats} scroll={{ x: 900 }} locale={{ emptyText: <Empty description="暂无格式模板" /> }} />
      </>,
    },
    {
      key: 'statistics', label: '发文统计', children: <>
        <Card size="small" style={{ marginBottom: 16 }}>
          <Space wrap>
            <InputNumber min={2020} max={2100} value={year} onChange={(value) => setYear(value || new Date().getFullYear())} addonBefore="年份" />
            <Select allowClear placeholder="全年" value={month} onChange={setMonth} style={{ width: 130 }} options={Array.from({ length: 12 }, (_, index) => ({ value: index + 1, label: `${index + 1}月` }))} />
            <Button onClick={loadStatistics}>查询</Button><Button type="primary" icon={<BarChartOutlined />} onClick={generateReport}>生成统计报告</Button>
          </Space>
        </Card>
        <Statistic title="登记发文总数" value={statistics?.total || 0} suffix="件" style={{ marginBottom: 16 }} />
        <Table rowKey={(record) => `${record.level}-${record.document_number}`} dataSource={statistics?.by_number || []} pagination={false}
          columns={[{ title: '级别', dataIndex: 'level' }, { title: '文号', dataIndex: 'document_number' }, { title: '发文数量', dataIndex: 'count' }]} />
        <Table style={{ marginTop: 20 }} rowKey="id" dataSource={statistics?.issues || []}
          columns={[{ title: '标题', dataIndex: 'title' }, { title: '文号', dataIndex: 'document_number' }, { title: '类型', dataIndex: 'file_type' }, { title: '发文时间', dataIndex: 'issued_at', render: (value: string) => new Date(value).toLocaleString('zh-CN') }]} />
      </>,
    },
  ];

  return <div>
    <Typography.Title level={3} style={{ marginTop: 0 }}>文号管理</Typography.Title>
    <Paragraph type="secondary">登记执行秘书生成公文的文号、授权范围和指定格式，并对发文进行年度或月度统计。</Paragraph>
    <Tabs items={tabItems} />

    <Modal title={editingNumber ? '编辑文号' : '登记文号'} open={numberModal} onCancel={() => setNumberModal(false)} onOk={saveNumber} destroyOnClose>
      <Form form={numberForm} layout="vertical">
        <Form.Item name="code" label="文号" rules={[{ required: true, message: '请输入完整文号' }]}><Input placeholder="例如：管字〔2026〕1号" /></Form.Item>
        <Form.Item name="name" label="名称"><Input placeholder="例如：公司综合管理发文" /></Form.Item>
        <Form.Item name="level" label="级别" rules={[{ required: true }]}><Select options={Object.entries(LEVEL_LABELS).map(([value, label]) => ({ value, label }))} disabled={Boolean(editingNumber)} /></Form.Item>
        <Form.Item noStyle shouldUpdate={(previous, current) => previous.level !== current.level}>{({ getFieldValue }) => <>
          {getFieldValue('level') === 'department' && <Form.Item name="department" label="所属部门" rules={[{ required: true, message: '请选择部门' }]}><Select options={departments.map((value) => ({ value, label: value }))} /></Form.Item>}
          {getFieldValue('level') === 'project' && <Form.Item name="project_id" label="所属项目" rules={[{ required: true, message: '请选择项目' }]}><Select showSearch optionFilterProp="label" options={projects.map((item) => ({ value: item.id, label: item.name }))} /></Form.Item>}
        </>}</Form.Item>
        <Form.Item name="description" label="说明"><TextArea rows={3} /></Form.Item>
        <Form.Item noStyle shouldUpdate={(previous, current) => previous.level !== current.level}>{({ getFieldValue }) => getFieldValue('level') === 'department' ? <Form.Item name="is_department_open" label="对所属部门全员开放" valuePropName="checked"><Switch /></Form.Item> : null}</Form.Item>
        {editingNumber && <Form.Item name="is_active" label="启用" valuePropName="checked"><Switch /></Form.Item>}
      </Form>
    </Modal>

    <Modal title={editingFormat ? '编辑格式库条目' : '录入格式库'} open={formatModal} onCancel={() => setFormatModal(false)} onOk={saveFormat} destroyOnClose width={720}>
      <Form form={formatForm} layout="vertical">
        <Form.Item name="name" label="格式名称" rules={[{ required: true, message: '请输入格式名称' }]}><Input /></Form.Item>
        <Form.Item name="file_type" label="格式类型" rules={[{ required: true }]}><Select options={fileTypes} disabled={Boolean(editingFormat)} /></Form.Item>
        <Form.Item name="description" label="格式简介"><TextArea rows={2} /></Form.Item>
        <Form.Item name="scope_level" label="授权级别" rules={[{ required: true }]}><Select options={Object.entries(LEVEL_LABELS).map(([value, label]) => ({ value, label }))} /></Form.Item>
        <Form.Item noStyle shouldUpdate={(previous, current) => previous.scope_level !== current.scope_level}>{({ getFieldValue }) => <>
          {getFieldValue('scope_level') === 'department' && <Form.Item name="department" label="所属部门" rules={[{ required: true, message: '请选择部门' }]}><Select options={departments.map((value) => ({ value, label: value }))} /></Form.Item>}
          {getFieldValue('scope_level') === 'project' && <Form.Item name="project_id" label="所属项目" rules={[{ required: true, message: '请选择项目' }]}><Select showSearch optionFilterProp="label" options={projects.map((item) => ({ value: item.id, label: item.name }))} /></Form.Item>}
          {getFieldValue('scope_level') === 'department' && <Form.Item name="is_department_open" label="对所属部门全员开放" valuePropName="checked"><Switch /></Form.Item>}
        </>}</Form.Item>
        {editingFormat && <Form.Item name="is_active" label="启用" valuePropName="checked"><Switch /></Form.Item>}
        <Form.Item name="config_json" label="格式配置 JSON"><TextArea rows={6} /></Form.Item>
        <Form.Item label="格式模板文件"><Upload maxCount={1} beforeUpload={(file) => { setUploadFile(file); return false; }} onRemove={() => { setUploadFile(null); return true; }}><Button icon={<UploadOutlined />}>选择模板文件</Button></Upload></Form.Item>
      </Form>
    </Modal>

    <Modal title="单项授权" open={Boolean(authorization)} onCancel={() => setAuthorization(null)} onOk={() => saveAuthorizations(authorization?.userIds || [])}>
      <Paragraph type="secondary">该授权会补充默认权限；选择的人员可使用此单个文号或格式。</Paragraph>
      <Select mode="multiple" style={{ width: '100%' }} value={authorization?.userIds || []}
        onChange={(userIds) => setAuthorization((current) => current ? { ...current, userIds } : current)}
        options={users.map((user) => ({ value: user.id, label: `${user.full_name}${user.department ? `（${user.department}）` : ''}` }))} />
    </Modal>

    <Modal title={`绑定格式：${bindingNumber?.code || ''}`} open={Boolean(bindingNumber)} onCancel={() => setBindingNumber(null)} onOk={saveBindings}>
      <Alert type="info" showIcon message="每个文号可按文件类型指定一个格式。未指定 DOCX 格式时，执行秘书会补齐并自动将新格式存入格式库。" style={{ marginBottom: 16 }} />
      {fileTypes.map((fileType) => <Form.Item key={fileType.value} label={fileType.label}>
        <Select allowClear value={bindings[fileType.value]} onChange={(value) => setBindings((current) => ({ ...current, [fileType.value]: value }))}
          options={formats.filter((format) => format.file_type === fileType.value && format.is_active).map((format) => ({ value: format.id, label: format.name }))} />
      </Form.Item>)}
    </Modal>

    <Modal title={report?.title} open={Boolean(report)} onCancel={() => setReport(null)} footer={<Button onClick={() => setReport(null)}>关闭</Button>} width={720}>
      <pre style={{ whiteSpace: 'pre-wrap', margin: 0 }}>{report?.content}</pre>
    </Modal>
  </div>;
};

export default DocumentGovernance;
