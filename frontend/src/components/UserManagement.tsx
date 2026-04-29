import React, { useEffect, useState } from 'react';
import { Table, Button, Modal, Form, Input, Select, Tag, message, Card, Space, InputNumber, Row, Col } from 'antd';
import { PlusOutlined, EditOutlined, DeleteOutlined } from '@ant-design/icons';
import client from '../api/client';
import { UserRole } from '../context/UserContext';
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

  const handleDelete = async (id: number) => {
    try {
      await client.delete(`/users/${id}`);
      message.success('User deleted');
      fetchUsers();
    } catch (error) {
      console.error(error);
      message.error('Failed to delete user');
    }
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
      title: '角色', 
      dataIndex: 'role', 
      key: 'role',
      render: (role: UserRole) => {
        let color = 'blue';
        if (role === UserRole.ADMIN) color = 'red';
        if (role === UserRole.PROJECT_MANAGER) color = 'gold';
        return <Tag color={color}>{role}</Tag>;
      }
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
    {
      title: '操作',
      key: 'actions',
      render: (_: any, record: User) => (
        <Space>
          <Button icon={<EditOutlined />} size="small" onClick={() => handleEdit(record)} />
          <Button icon={<DeleteOutlined />} size="small" danger onClick={() => handleDelete(record.id)} />
        </Space>
      )
    }
  ];

  return (
    <div style={{ padding: 24 }}>
      <Card title="人员/专家库管理" extra={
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
                    {Object.values(UserRole).map(role => (
                        <Option key={role} value={role}>{role}</Option>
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
