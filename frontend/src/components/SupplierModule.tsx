import React, { useState, useEffect } from 'react';
import { Card, Table, Button, Input, message, Modal, Form, Select, Rate, Tag, Space, Popconfirm, Divider, Grid, List, Typography } from 'antd';
import { PlusOutlined, SearchOutlined, RobotOutlined, DeleteOutlined, EditOutlined } from '@ant-design/icons';

const { Option } = Select;
const { TextArea } = Input;
const { Text } = Typography;
const { useBreakpoint } = Grid;

import client from '../api/client';

interface Supplier {
  id: number;
  name: string;
  category: string;
  contact_person?: string;
  contact_phone?: string;
  email?: string;
  address?: string;
  website?: string;
  business_scope?: string;
  main_products?: string;
  rating_price: number;
  rating_service: number;
  rating_communication: number;
  rating_credit: number;
  tags?: string;
  ai_summary?: string;
}

const SupplierModule: React.FC = () => {
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(false);
  const [searchText, setSearchText] = useState('');
  const [filterCategory, setFilterCategory] = useState<string | undefined>(undefined);

  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form] = Form.useForm();
  const [enriching, setEnriching] = useState(false);

  const categories = [
    '建设单位', '咨询单位', '设计单位', '勘察单位',
    '监理单位', '施工单位', '设备供应单位', '其他',
  ];

  const fetchSuppliers = async () => {
    setLoading(true);
    try {
      const params: any = {};
      if (searchText) params.name = searchText;
      if (filterCategory) params.category = filterCategory;

      const res = await client.get('/suppliers/', { params });
      setSuppliers(res.data);
    } catch (error) {
      message.error('获取供应商列表失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSuppliers();
  }, [filterCategory]);

  const handleSearch = () => {
    fetchSuppliers();
  };

  const handleCreateOrUpdate = async (values: any) => {
    try {
      const payload = { ...values };

      if (editingId) {
        await client.patch(`/suppliers/${editingId}`, payload);
        message.success('更新成功');
      } else {
        await client.post('/suppliers/', payload);
        message.success('创建成功');
      }
      setIsModalOpen(false);
      form.resetFields();
      setEditingId(null);
      fetchSuppliers();
    } catch (error) {
      message.error('操作失败');
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await client.delete(`/suppliers/${id}`);
      message.success('删除成功');
      fetchSuppliers();
    } catch (error) {
      message.error('删除失败');
    }
  };

  const handleAIEnrich = async () => {
    const name = form.getFieldValue('name');
    if (!name) {
      message.warning('请先输入公司名称');
      return;
    }
    setEnriching(true);
    try {
      message.loading({ content: 'AI正在全网搜集信息...', key: 'enrich' });
      const res = await client.post('/suppliers/enrich-info', null, { params: { company_name: name } });

      if (res.data) {
        const current = form.getFieldsValue();
        const newData = { ...current, ...res.data };
        form.setFieldsValue(newData);
        message.success({ content: '信息补全成功', key: 'enrich' });
      } else {
        message.warning({ content: '未找到相关信息', key: 'enrich' });
      }
    } catch (error) {
      message.error({ content: 'AI补全失败', key: 'enrich' });
    } finally {
      setEnriching(false);
    }
  };

  const openEditModal = (record: Supplier) => {
    setEditingId(record.id);
    form.setFieldsValue(record);
    setIsModalOpen(true);
  };

  const openCreateModal = () => {
    setEditingId(null);
    form.resetFields();
    form.setFieldsValue({
      rating_price: 3,
      rating_service: 3,
      rating_communication: 3,
      rating_credit: 3,
    });
    setIsModalOpen(true);
  };

  const columns = [
    {
      title: '名称',
      dataIndex: 'name',
      key: 'name',
      render: (text: string) => <b>{text}</b>,
    },
    {
      title: '分类',
      dataIndex: 'category',
      key: 'category',
      render: (text: string) => <Tag color="blue">{text}</Tag>,
    },
    {
      title: '联系人',
      dataIndex: 'contact_person',
      key: 'contact_person',
    },
    {
      title: '综合评分',
      key: 'rating',
      render: (_: any, record: Supplier) => {
        const avg = (record.rating_price + record.rating_service + record.rating_communication + record.rating_credit) / 4;
        return <Rate disabled allowHalf value={avg} style={{ fontSize: 12 }} />;
      },
    },
    {
      title: '操作',
      key: 'action',
      render: (_: any, record: Supplier) => (
        <Space size="middle">
          <Button type="text" icon={<EditOutlined />} onClick={() => openEditModal(record)} />
          <Popconfirm title="确定删除?" onConfirm={() => handleDelete(record.id)}>
            <Button type="text" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const renderMobileList = () => (
    <List
      loading={loading}
      dataSource={suppliers}
      locale={{ emptyText: '暂无供应商数据' }}
      renderItem={(item) => {
        const avg = (item.rating_price + item.rating_service + item.rating_communication + item.rating_credit) / 4;
        return (
          <Card key={item.id} size="small" style={{ marginBottom: 12, borderRadius: 12 }}>
            <Space direction="vertical" size={10} style={{ width: '100%' }}>
              <div>
                <Text strong style={{ fontSize: 16 }}>{item.name}</Text>
              </div>
              <Space wrap>
                <Tag color="blue">{item.category}</Tag>
                {item.contact_person && <Tag>{item.contact_person}</Tag>}
              </Space>
              <div>
                <Text type="secondary">综合评分</Text>
                <div style={{ marginTop: 4 }}>
                  <Rate disabled allowHalf value={avg} style={{ fontSize: 14 }} />
                </div>
              </div>
              {item.contact_phone && <Text type="secondary">电话：{item.contact_phone}</Text>}
              <Space style={{ width: '100%', justifyContent: 'space-between' }}>
                <Button type="link" icon={<EditOutlined />} onClick={() => openEditModal(item)}>编辑</Button>
                <Popconfirm title="确定删除?" onConfirm={() => handleDelete(item.id)}>
                  <Button type="link" danger icon={<DeleteOutlined />}>删除</Button>
                </Popconfirm>
              </Space>
            </Space>
          </Card>
        );
      }}
    />
  );

  return (
    <div style={{ padding: isMobile ? 12 : 24 }}>
      <Card
        title="供应商管理库"
        extra={
          <Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal} block={isMobile}>
            新增供应商
          </Button>
        }
        bodyStyle={{ padding: isMobile ? 12 : 24 }}
      >
        <Space direction={isMobile ? 'vertical' : 'horizontal'} style={{ marginBottom: 16, width: '100%' }} size={12}>
          <Input
            placeholder="搜索供应商名称"
            prefix={<SearchOutlined />}
            value={searchText}
            onChange={e => setSearchText(e.target.value)}
            onPressEnter={handleSearch}
            style={{ width: isMobile ? '100%' : 220 }}
          />
          <Select
            placeholder="分类筛选"
            allowClear
            style={{ width: isMobile ? '100%' : 180 }}
            onChange={setFilterCategory}
          >
            {categories.map(c => <Option key={c} value={c}>{c}</Option>)}
          </Select>
          <Button block={isMobile} onClick={handleSearch}>查询</Button>
        </Space>

        {isMobile ? renderMobileList() : (
          <Table
            columns={columns}
            dataSource={suppliers}
            rowKey="id"
            loading={loading}
          />
        )}
      </Card>

      <Modal
        title={editingId ? '编辑供应商' : '新增供应商'}
        open={isModalOpen}
        onCancel={() => setIsModalOpen(false)}
        footer={null}
        width={isMobile ? '96%' : 800}
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={handleCreateOrUpdate}
        >
          <Form.Item label="公司名称" name="name" rules={[{ required: true }]}>
            <Input placeholder="输入全称" />
          </Form.Item>

          <Button
            type="dashed"
            icon={<RobotOutlined />}
            onClick={handleAIEnrich}
            loading={enriching}
            style={{ marginBottom: 24, width: '100%' }}
          >
            AI 自动补全信息 (DeepSeek)
          </Button>

          <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr' : '1fr 1fr', gap: 16 }}>
            <Form.Item label="分类" name="category" rules={[{ required: true }]}>
              <Select>
                {categories.map(c => <Option key={c} value={c}>{c}</Option>)}
              </Select>
            </Form.Item>
            <Form.Item label="网址" name="website">
              <Input />
            </Form.Item>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr' : '1fr 1fr', gap: 16 }}>
            <Form.Item label="联系人" name="contact_person">
              <Input />
            </Form.Item>
            <Form.Item label="联系电话" name="contact_phone">
              <Input />
            </Form.Item>
          </div>

          <Form.Item label="地址" name="address">
            <Input />
          </Form.Item>

          <Form.Item label="经营范围" name="business_scope">
            <TextArea rows={3} />
          </Form.Item>

          <Form.Item label="擅长标签" name="tags" help="多个标签用逗号分隔">
            <Input />
          </Form.Item>

          <Divider>信用与评价 (1-5分)</Divider>

          <div style={{ display: 'grid', gridTemplateColumns: isMobile ? '1fr 1fr' : '1fr 1fr 1fr 1fr', gap: 16 }}>
            <Form.Item label="价格竞争力" name="rating_price">
              <Rate allowHalf />
            </Form.Item>
            <Form.Item label="服务质量" name="rating_service">
              <Rate allowHalf />
            </Form.Item>
            <Form.Item label="沟通效率" name="rating_communication">
              <Rate allowHalf />
            </Form.Item>
            <Form.Item label="信用状况" name="rating_credit">
              <Rate allowHalf />
            </Form.Item>
          </div>

          <Form.Item>
            <Space direction={isMobile ? 'vertical' : 'horizontal'} style={{ width: '100%', justifyContent: 'flex-end' }}>
              <Button block={isMobile} onClick={() => setIsModalOpen(false)}>取消</Button>
              <Button block={isMobile} type="primary" htmlType="submit">保存</Button>
            </Space>
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
};

export default SupplierModule;
