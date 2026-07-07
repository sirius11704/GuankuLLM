import React, { useEffect, useState } from 'react';
import { Table, Button, Form, Input, DatePicker, message, Tag, Card, Select, InputNumber, Drawer, Popconfirm, Space, Upload, Typography, Grid, List } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined, UploadOutlined, ProjectOutlined, EnvironmentOutlined, UserOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import client from '../api/client';
import type { Project, PersonnelItem } from '../types';
import dayjs from 'dayjs';
import { useUser, UserRole } from '../context/UserContext';
import { pageContainer, surfaceCard, formGrid } from '../styles/utilities';

const { Option } = Select;
const { Title, Text } = Typography;
const { useBreakpoint } = Grid;

const ProjectList: React.FC = () => {
  const { currentUserRole } = useUser();
  const [projects, setProjects] = useState<Project[]>([]);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [editingProject, setEditingProject] = useState<Project | null>(null);
  const [form] = Form.useForm();
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const [personnelList, setPersonnelList] = useState<PersonnelItem[]>([]);

  const fetchProjects = async () => {
    try {
      const response = await client.get<Project[]>('/projects/');
      setProjects(response.data);
    } catch { message.error('获取项目列表失败'); }
  };

  useEffect(() => {
    fetchProjects();
    client.get<PersonnelItem[]>('/personnel/').then(r => setPersonnelList(r.data || [])).catch(() => {});
  }, []);

  const handleFileUpload = async (options: any, fieldName: string) => {
    const { onSuccess, onError, file } = options;
    const formData = new FormData();
    formData.append('file', file);
    try {
      const res = await client.post('/projects/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      form.setFieldsValue({ [fieldName]: res.data.path });
      message.success(`${file.name} 上传成功`);
      onSuccess(res.data);
    } catch (err) {
      console.error(err);
      message.error('上传失败');
      onError(err);
    }
  };

  const handleCreateOrUpdate = async (values: any) => {
    const projectData = {
      ...values,
      start_date: values.start_date?.format('YYYY-MM-DD'),
      end_date: values.end_date?.format('YYYY-MM-DD'),
    };

    try {
      if (editingProject) {
        await client.patch(`/projects/${editingProject.id}`, projectData);
        message.success('项目更新成功');
      } else {
        await client.post('/projects/', projectData);
        message.success('项目创建成功');
      }
      setIsDrawerOpen(false);
      setEditingProject(null);
      form.resetFields();
      fetchProjects();
    } catch (error) {
      console.error(error);
      message.error(editingProject ? '更新项目失败' : '创建项目失败');
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await client.delete(`/projects/${id}`);
      message.success('项目删除成功');
      fetchProjects();
    } catch (error) {
      console.error(error);
      message.error('删除项目失败');
    }
  };

  const openDrawer = (project?: Project) => {
    if (project) {
      setEditingProject(project);
      form.setFieldsValue({
        ...project,
        start_date: project.start_date ? dayjs(project.start_date) : null,
        end_date: project.end_date ? dayjs(project.end_date) : null,
      });
    } else {
      setEditingProject(null);
      form.resetFields();
    }
    setIsDrawerOpen(true);
  };

  const getStatus = (record: Project) => {
    if (record.status === 'Finished' || record.status === '已结束') return { text: '已结束', color: 'green' };
    if (record.all_tasks_completed) {
      return { text: '已结束', color: 'green' };
    }

    const now = dayjs();
    const start = record.start_date ? dayjs(record.start_date) : null;
    const end = record.end_date ? dayjs(record.end_date) : null;

    if (end && now.isAfter(end)) return { text: '已超期', color: 'red' };
    if (start && now.isBefore(start)) return { text: '筹备中', color: 'orange' };

    return { text: '进行中', color: 'blue' };
  };

  const columns = [
    { title: 'ID', dataIndex: 'id', key: 'id', width: 60 },
      {
        title: '项目名称',
        dataIndex: 'name',
        key: 'name',
        render: (text: string, record: Project) => currentUserRole === UserRole.GUEST ? <b>{text}</b> : <Link to={`/projects/${record.id}`}><b>{text}</b></Link>,
      },
{ title: '项目类型', dataIndex: 'project_type', key: 'project_type' },
    { title: '建设单位', dataIndex: 'construction_unit_name', key: 'construction_unit_name' },
    { title: '项目地点', dataIndex: 'location', key: 'location' },
    { title: '负责人', dataIndex: 'manager_name', key: 'manager_name' },
    {
      title: '状态',
      key: 'status',
      render: (_: any, record: Project) => {
        const { text, color } = getStatus(record);
        return <Tag color={color}>{text}</Tag>;
      },
    },
    {
      title: '操作',
      key: 'action',
      render: (_: any, record: Project) => (currentUserRole === UserRole.ADMIN || currentUserRole === UserRole.PROJECT_MANAGER) ? (
        <Space>
          <Button icon={<EditOutlined />} size="small" onClick={() => openDrawer(record)}>编辑</Button>
          <Popconfirm title="确定删除该项目吗？" onConfirm={() => handleDelete(record.id)}>
            <Button icon={<DeleteOutlined />} size="small" danger>删除</Button>
          </Popconfirm>
        </Space>
      ) : null,
    },
  ];

  return (
    <div style={pageContainer(isMobile)}>
      <div style={{ marginBottom: 20, display: 'flex', justifyContent: 'space-between', alignItems: isMobile ? 'flex-start' : 'center', flexDirection: isMobile ? 'column' : 'row', gap: 12 }}>
        <div>
          <Title level={isMobile ? 4 : 3} style={{ marginBottom: 4 }}>项目管理</Title>
          <Text type="secondary">支持移动端快速查看项目状态与基础信息</Text>
        </div>
        {currentUserRole === UserRole.ADMIN && (
          <Button type="primary" block={isMobile} icon={<PlusOutlined />} onClick={() => openDrawer()}>
            新增项目
          </Button>
        )}
      </div>

      <Card style={surfaceCard()} bodyStyle={{ padding: 0 }}>
        <div style={{ padding: isMobile ? '14px 16px' : '16px 20px', borderBottom: '1px solid #f0f0f0', display: 'flex', alignItems: isMobile ? 'flex-start' : 'center', justifyContent: 'space-between', flexDirection: isMobile ? 'column' : 'row', gap: 8 }}>
          <Space>
            <ProjectOutlined style={{ color: '#1677ff' }} />
            <Text strong>项目管理列表</Text>
          </Space>
          <Tag color="blue">共 {projects.length} 个</Tag>
        </div>
        {isMobile ? (
          <List
            dataSource={projects}
            rowKey={(record) => record.id}
            split
            renderItem={(record) => {
              const { text, color } = getStatus(record);
              return (
                <List.Item
                  style={{ padding: '14px 16px' }}
                  actions={
                    (currentUserRole === UserRole.ADMIN || currentUserRole === UserRole.PROJECT_MANAGER)
                      ? [
                          <Button key="edit" type="link" size="small" icon={<EditOutlined />} onClick={() => openDrawer(record)}>
                            编辑
                          </Button>,
                          <Popconfirm key="delete" title="确定删除该项目吗？" onConfirm={() => handleDelete(record.id)}>
                            <Button type="link" size="small" danger icon={<DeleteOutlined />}>
                              删除
                            </Button>
                          </Popconfirm>,
                        ]
                      : []
                  }
                >
                  <div style={{ width: '100%' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'flex-start', marginBottom: 8 }}>
                      {currentUserRole === UserRole.GUEST ? (
                        <span style={{ fontWeight: 700, fontSize: 16 }}>{record.name}</span>
                      ) : (
                        <Link to={`/projects/${record.id}`} style={{ fontWeight: 700, fontSize: 16 }}>
                          {record.name}
                        </Link>
                      )}
                      <Tag color={color}>{text}</Tag>
                    </div>
                    <Space direction="vertical" size={6} style={{ width: '100%' }}>
                      <Text type="secondary">类型：{record.project_type || '--'}</Text>
                      <Space size={6} wrap>
                        <EnvironmentOutlined style={{ color: '#8c8c8c' }} />
                        <Text>{record.location || '未填写项目地点'}</Text>
                      </Space>
                      <Space size={6} wrap>
                        <UserOutlined style={{ color: '#8c8c8c' }} />
                        <Text>{record.manager_name || '未指定负责人'}</Text>
                      </Space>
                      <Text type="secondary">建设单位：{record.construction_unit_name || '--'}</Text>
                    </Space>
                  </div>
                </List.Item>
              );
            }}
            pagination={{ pageSize: 8, size: 'small' }}
          />
        ) : (
          <Table
            dataSource={projects}
            columns={columns}
            rowKey={(record) => record.id}
            pagination={{ pageSize: 10 }}
            scroll={{ x: 960 }}
          />
        )}
      </Card>

      <Drawer
        title={editingProject ? '编辑项目' : '新增项目'}
        size={isMobile ? 'default' : 'large'}
        width={isMobile ? '100%' : undefined}
        onClose={() => setIsDrawerOpen(false)}
        open={isDrawerOpen}
        styles={{ body: { paddingBottom: 80, background: '#f8fafc' } }}
        footer={
          <div style={{ textAlign: 'right' }}>
            <Space direction={isMobile ? 'vertical' : 'horizontal'} style={{ width: isMobile ? '100%' : 'auto' }}>
              <Button block={isMobile} onClick={() => setIsDrawerOpen(false)}>取消</Button>
              <Button block={isMobile} onClick={() => form.submit()} type="primary">
                提交
              </Button>
            </Space>
          </div>
        }
      >
        <Form form={form} onFinish={handleCreateOrUpdate} layout="vertical">
          <Card style={{ ...surfaceCard(), marginBottom: 16 }} title="项目基本信息">
            <div style={formGrid(isMobile)}>
              <Form.Item name="name" label="项目名称" rules={[{ required: true }]}>
                <Input placeholder="请输入项目名称" />
              </Form.Item>
              <Form.Item name="project_type" label="项目类型" rules={[{ required: true }]}>
                <Select placeholder="请选择项目类型">
                  <Option value="建筑">建筑</Option>
                  <Option value="土木">土木</Option>
                  <Option value="机电">机电</Option>
                  <Option value="IT">IT</Option>
                </Select>
              </Form.Item>
            </div>

            <Form.Item name="overview" label="项目概况" rules={[{ required: true, message: '请输入项目概况' }]}>
              <Input.TextArea rows={3} placeholder="请输入项目概况描述" />
            </Form.Item>

            <div style={formGrid(isMobile)}>
              <Form.Item name="location" label="项目所在地" rules={[{ required: true }]}>
                <Input placeholder="请输入项目所在地" />
              </Form.Item>
              <Form.Item name="industry_type" label="行业类型" rules={[{ required: true }]}>
                <Input placeholder="请输入行业类型 (用于AI生成参考)" />
              </Form.Item>
            </div>

            <div style={formGrid(isMobile)}>
              <Form.Item name="start_date" label="项目开始日期" rules={[{ required: true }]}>
                <DatePicker style={{ width: '100%' }} />
              </Form.Item>
              <Form.Item name="end_date" label="项目计划结束日期" rules={[{ required: true }]}>
                <DatePicker style={{ width: '100%' }} />
              </Form.Item>
            </div>

            <div style={formGrid(isMobile)}>
              <Form.Item name="investment_scale" label="投资规模 (万元)" rules={[{ required: true }]}>
                <InputNumber style={{ width: '100%' }} min={0} />
              </Form.Item>
              <Form.Item name="contract_amount" label="合同金额 (万元)" rules={[{ required: true }]}>
                <InputNumber style={{ width: '100%' }} min={0} />
              </Form.Item>
            </div>
            <Form.Item name="investment_source" label="资金来源">
              <Select placeholder="请选择资金来源">
                <Option value="财政资金">财政资金</Option>
                <Option value="自有资金">自有资金</Option>
                <Option value="银行贷款">银行贷款</Option>
                <Option value="REITs">REITs</Option>
                <Option value="PPP">PPP</Option>
              </Select>
            </Form.Item>
          </Card>

          <Card style={{ ...surfaceCard(), marginBottom: 16 }} title="建设单位信息">
            <div style={formGrid(isMobile)}>
              <Form.Item name="construction_unit_name" label="建设单位名称" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
              <Form.Item name="construction_unit_type" label="建设单位类型" rules={[{ required: true }]}>
                <Select>
                  <Option value="机关">机关</Option>
                  <Option value="事业单位">事业单位</Option>
                  <Option value="国企">国企</Option>
                  <Option value="私企">私企</Option>
                </Select>
              </Form.Item>
            </div>
            <div style={formGrid(isMobile)}>
              <Form.Item name="construction_unit_credit_code" label="统一信用代码">
                <Input />
              </Form.Item>
              <Form.Item name="construction_unit_address" label="建设单位地址">
                <Input />
              </Form.Item>
            </div>
            <div style={formGrid(isMobile)}>
              <Form.Item name="construction_unit_manager" label="建设单位负责人" rules={[{ required: true }]}>
                <Input />
              </Form.Item>
              <Form.Item name="construction_unit_manager_contact" label="负责人联系方式">
                <Input />
              </Form.Item>
            </div>
          </Card>

          <Card style={surfaceCard()} title="立项与核准">
            <div style={formGrid(isMobile)}>
              <Form.Item name="contract_field" label="合同领域" rules={[{ required: true, message: '请选择合同领域' }]}>
                <Select placeholder="请选择细分领域">
                  <Option value="全过程咨询">全过程咨询</Option>
                  <Option value="项目可行性研究">项目可行性研究</Option>
                  <Option value="专项研究报告编制">专项研究报告编制</Option>
                  <Option value="项目管理咨询">项目管理咨询</Option>
                  <Option value="项目专项咨询">项目专项咨询</Option>
                </Select>
              </Form.Item>
              <Form.Item name="approval_department" label="立项核准部门" rules={[{ required: true }]}>
                <Select>
                  <Option value="发改委">发改委</Option>
                  <Option value="财政">财政</Option>
                  <Option value="上级主管部门">上级主管部门</Option>
                  <Option value="企业内部立项">企业内部立项</Option>
                </Select>
              </Form.Item>
            </div>
            <div style={formGrid(isMobile)}>
              <Form.Item name="approval_file_path" label="立项核准文件">
                <Space.Compact style={{ width: '100%' }} block>
                  <Form.Item name="approval_file_path" noStyle>
                    <Input style={{ width: 'calc(100% - 100px)' }} readOnly placeholder="请上传文件" />
                  </Form.Item>
                  <Upload customRequest={(options) => handleFileUpload(options, 'approval_file_path')} showUploadList={false}>
                    <Button icon={<UploadOutlined />}>上传</Button>
                  </Upload>
                </Space.Compact>
              </Form.Item>
              <Form.Item name="country_code" label="项目国家码">
                <Input />
              </Form.Item>
            </div>
            <Form.Item name="manager_name" label="项目负责人" rules={[{ required: true, message: '请选择负责人' }]}>
              <Select placeholder="选择系统中的人员" showSearch optionFilterProp="label"
                notFoundContent="暂无人员，请先在人员管理中添加">
                {personnelList.map(p => (
                  <Select.Option key={p.id} value={p.name} label={p.name}>
                    {p.name}{p.department ? ` (${p.department})` : ''}
                  </Select.Option>
                ))}
              </Select>
            </Form.Item>
          </Card>
        </Form>
      </Drawer>
    </div>
  );
};

export default ProjectList;
