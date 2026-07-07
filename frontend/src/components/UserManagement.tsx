import React, { useEffect, useState } from 'react';
import { Table, Button, Modal, Form, Input, Select, Tag, message, Card, Space, InputNumber, Row, Col } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import client from '../api/client';
import { UserRole, ROLE_LABELS } from '../context/UserContext';
import type { User } from '../types';

const { Option } = Select;
const { TextArea } = Input;

const UserManagement: React.FC = () => {
  const [users, setUsers] = useState<User[]>([]);
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [form] = Form.useForm();

  const fetchUsers = async () => {
    try {
      const response = await client.get<User[]>('/users/');
      setUsers(response.data);
    } catch (error) {
      console.error(error);
      message.error('Failed to fetch users');
    }
  };

  useEffect(() => {
    fetchUsers();
  }, []);

  const handleCreateOrUpdate = async (values: any) => {
    try {
      if (editingUser) {
        // Update
        await client.patch(`/users/${editingUser.id}`, values);
        message.success('User updated successfully');
      } else {
        // Create
        // Password is now required for creation
        await client.post('/users/', values);
        message.success('User created successfully');
      }
      setIsModalOpen(false);
      setEditingUser(null);
      form.resetFields();
      fetchUsers();
    } catch (error) {
      console.error(error);
      message.error('Operation failed');
    }
  };

  const handleEdit = (user: User) => {
    setEditingUser(user);
    form.setFieldsValue(user);
    setIsModalOpen(true);
  };

  const [deleteConfirmText, setDeleteConfirmText] = useState('');

  const handleDelete = async (id: number, username: string) => {
    Modal.confirm({
      title: '⚠️ 删除用户确认',
      content: (
        <div>
          <p>正在删除用户 <b style={{ color: '#ff4d4f' }}>{username}</b> (ID: {id})</p>
          <p>此操作不可撤销，删除后数据无法恢复。</p>
          <p style={{ marginTop: 12 }}>请输入 <b>DELETE</b> 确认：</p>
          <Input placeholder="输入 DELETE 确认" onChange={(e) => setDeleteConfirmText(e.target.value)} style={{ marginTop: 4 }} autoFocus />
        </div>
      ),
      okText: '确认删除',
      okType: 'danger',
      okButtonProps: { disabled: deleteConfirmText !== 'DELETE' },
      onOk: async () => {
        try {
          await client.delete(`/users/${id}`);
          message.success('用户已删除');
          setDeleteConfirmText('');
          fetchUsers();
        } catch (error) { message.error('删除失败'); }
      },
      onCancel: () => setDeleteConfirmText(''),
    });
  };

  const columns = [
    { title: 'ID', dataIndex: 'id', key: 'id', width: 60 },
    { 
        title: '姓名/用户名', 
        key: 'name',
        render: (_:any, record: User) => (
            <div>
                <div style={{fontWeight: 'bold'}}>{record.full_name}</div>
                <div style={{color: '#888', fontSize: 12}}>{record.username}</div>
            </div>
        )
    },
    { title: '职称', dataIndex: 'title', key: 'title' },
    { 
      title: '角色', dataIndex: 'role', key: 'role',
      render: (role: string) => {
        const cmap: Record<string,string>={'Administrator':'red','Project Manager':'gold','Professional Engineer':'blue','Guest':'default'};
        return <Tag color={cmap[role]||'blue'}>{ROLE_LABELS[role]||role}</Tag>;
      },
    },
    { 
        title: '专业特长', 
        dataIndex: 'specialties', 
        key: 'specialties',
        render: (text: string) => text ? text.split(/[,，]/).map(tag => <Tag key={tag}>{tag.trim()}</Tag>) : '-'
    },
    { 
        title: '证书', 
        dataIndex: 'certificates', 
        key: 'certificates',
        render: (text: string) => text ? text.split(/[,，]/).map(tag => <Tag color="green" key={tag}>{tag.trim()}</Tag>) : '-'
    },
    { title: '经验(年)', dataIndex: 'years_of_experience', key: 'years_of_experience', width: 100 },
    { 
      title: '状态', 
      dataIndex: 'is_active', 
      key: 'is_active',
      render: (active: boolean) => <Tag color={active ? 'green' : 'red'}>{active ? 'Active' : 'Inactive'}</Tag>
    },
    { title: '备注', dataIndex: 'notes', key: 'notes', render: (t: string|null) => t || '-' },
    {
      title: '操作',
      key: 'actions',
      render: (_: any, record: User) => (
        <Space>
          <Button icon={<EditOutlined />} size="small" onClick={() => handleEdit(record)} />
          <Button icon={<DeleteOutlined />} size="small" danger onClick={() => handleDelete(record.id, record.username)} />
        </Space>
      )
    }
  ];

  return (
    <div style={{ padding: 24 }}>
      <Card title="用户管理" extra={
        <Button type="primary" icon={<PlusOutlined />} onClick={() => { setEditingUser(null); form.resetFields(); setIsModalOpen(true); }}>
          新增人员
        </Button>
      }>
        <Table columns={columns} dataSource={users} rowKey="id" />
      </Card>

      <Modal
        title={editingUser ? "编辑人员信息" : "新增人员"}
        open={isModalOpen}
        onOk={() => form.submit()}
        onCancel={() => setIsModalOpen(false)}
        width={700}
      >
        <Form form={form} layout="vertical" onFinish={handleCreateOrUpdate}>
          <Row gutter={16}>
            <Col span={12}>
                <Form.Item name="username" label="用户名" rules={[{ required: true }]}>
                    <Input disabled={!!editingUser} />
                </Form.Item>
            </Col>
            <Col span={12}>
                <Form.Item name="password" label={editingUser ? "重置密码 (留空不修改)" : "密码"} rules={[{ required: !editingUser }]}>
                    <Input.Password placeholder={editingUser ? "请输入新密码" : "请输入密码"} />
                </Form.Item>
            </Col>
          </Row>
          
          <Row gutter={16}>
            <Col span={12}>
                <Form.Item name="is_active" label="状态" initialValue={true}>
                    <Select>
                        <Option value={true}>Active</Option>
                        <Option value={false}>Inactive</Option>
                    </Select>
                </Form.Item>
            </Col>
          </Row>
          
          <Row gutter={16}>
            <Col span={12}>
                <Form.Item name="full_name" label="真实姓名" rules={[{ required: true }]}>
                    <Input />
                </Form.Item>
            </Col>
            <Col span={12}>
                <Form.Item name="role" label="角色" rules={[{ required: true }]}>
                    <Select>
                    {Object.entries(UserRole).map(([k,v]) => (
                        <Option key={v} value={v}>{ROLE_LABELS[v] || k}</Option>
                    ))}
                    </Select>
                </Form.Item>
            </Col>
          </Row>

          <Row gutter={16}>
            <Col span={12}>
                <Form.Item name="title" label="职称/职位">
                    <Input placeholder="例如：高级工程师" />
                </Form.Item>
            </Col>
            <Col span={12}>
                <Form.Item name="email" label="邮箱">
                    <Input />
                </Form.Item>
            </Col>
          </Row>

          <Row gutter={16}>
            <Col span={12}>
                <Form.Item name="phone" label="电话">
                    <Input />
                </Form.Item>
            </Col>
            <Col span={12}>
                <Form.Item name="years_of_experience" label="从业年限">
                    <InputNumber min={0} style={{ width: '100%' }} />
                </Form.Item>
            </Col>
          </Row>

          <Form.Item name="notes" label="备注">
            <Input placeholder="例如：董事长、总工程师、部门经理" />
          </Form.Item>

          <Form.Item name="specialties" label="专业特长 (用逗号分隔)">
            <TextArea rows={2} placeholder="例如：建筑结构, 工程造价, 暖通设计" />
          </Form.Item>

          <Form.Item name="certificates" label="持有证书 (用逗号分隔)">
            <TextArea rows={2} placeholder="例如：注册造价工程师, 一级建造师, PMP" />
          </Form.Item>

        </Form>
      </Modal>
    </div>
  );
};

export default UserManagement;
