import React, { useState, useEffect } from 'react';
import { Card, Row, Col, message, Table, Button, Space, Popconfirm, Tag, Grid, List, Typography } from 'antd';
import { FileWordOutlined, FilePdfOutlined, FileTextOutlined, ProjectOutlined, DeleteOutlined, EditOutlined, FileSearchOutlined, HistoryOutlined } from '@ant-design/icons';
import client from '../api/client';
import CorrespondenceEditor from './Editor/CorrespondenceEditor';
import MinutesEditor from './Editor/MinutesEditor';
import FeasibilityEditor from './Editor/FeasibilityEditor';
import ManagementPlanEditor from './Editor/ManagementPlanEditor';
import MonthlyEditor from './Editor/MonthlyEditor';
import SummaryEditor from './Editor/SummaryEditor';
import FileCheck from './Editor/FileCheck';
import { useUser, UserRole } from '../context/UserContext';

const { useBreakpoint } = Grid;
const { Title, Text } = Typography;

const docTypes = [
  { key: 'Letter', title: '往来公函', icon: <FileWordOutlined style={{ color: '#1890ff' }} /> },
  { key: 'Minutes', title: '会议纪要', icon: <FileTextOutlined style={{ color: '#52c41a' }} /> },
  { key: 'Feasibility', title: '可行性研究报告', icon: <FileWordOutlined style={{ color: '#1890ff' }} /> },
  { key: 'Plan', title: '项目管理规划', icon: <ProjectOutlined style={{ color: '#722ed1' }} /> },
  { key: 'Monthly', title: '项目月报', icon: <FilePdfOutlined style={{ color: '#ff4d4f' }} /> },
  { key: 'Summary', title: '项目总结报告', icon: <FilePdfOutlined style={{ color: '#ff4d4f' }} /> },
  { key: 'Check', title: '智能文件审校', icon: <FileSearchOutlined style={{ color: '#faad14' }} /> },
];

const DocumentEditor: React.FC = () => {
  const { currentUserRole } = useUser();
  const isGuest = currentUserRole === UserRole.GUEST;
  const [activeModule, setActiveModule] = useState<string | null>(null);
  const [documents, setDocuments] = useState<any[]>([]);
  const [editingDoc, setEditingDoc] = useState<any>(null);
  const screens = useBreakpoint();
  const isMobile = !screens.md;

  useEffect(() => {
      fetchDocuments();
  }, []);

  const fetchDocuments = async () => {
      try {
          const res = await client.get('/editor/documents');
          setDocuments(res.data.sort((a: any, b: any) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()));
      } catch (err) {
          message.error("无法加载文档列表");
      }
  };

  const handleDelete = async (id: number) => {
      if (isGuest) {
          message.warning('游客账户仅可查看，无法删除文档');
          return;
      }
      try {
          await client.delete(`/editor/documents/${id}`);
          message.success("删除成功");
          fetchDocuments();
      } catch (err) {
          message.error("删除失败");
      }
  };

  const handleEdit = (doc: any) => {
      if (isGuest) {
          message.warning('游客账户仅可查看页面，不能编辑文档');
          return;
      }
      setEditingDoc(doc);
      setActiveModule(doc.module_type);
  };

  const handleModuleSelect = (key: string) => {
      if (isGuest) {
          message.warning('游客账户仅可查看页面，不能新建或编辑文档');
          return;
      }
      setEditingDoc(null); // Clear editing state when creating new
      if (key === 'Check') {
          setActiveModule(key);
          return;
      }
      if (key === 'Letter' || key === 'Minutes' || key === 'Feasibility' || key === 'Plan' || key === 'Monthly' || key === 'Summary' || key === 'FileCheck') {
          setActiveModule(key);
      } else {
          message.info("该模块暂未开放");
      }
  };

  if (activeModule === 'Check') {
      return <FileCheck onBack={() => setActiveModule(null)} />;
  }

  if (activeModule === 'Letter') {
      return <CorrespondenceEditor 
          onBack={() => { setActiveModule(null); setEditingDoc(null); fetchDocuments(); }} 
          editDocument={editingDoc}
          onSaveSuccess={() => { setActiveModule(null); setEditingDoc(null); fetchDocuments(); }}
      />;
  }

  if (activeModule === 'Minutes') {
      return <MinutesEditor 
          onBack={() => { setActiveModule(null); setEditingDoc(null); fetchDocuments(); }} 
          editDocument={editingDoc}
          onSaveSuccess={() => { setActiveModule(null); setEditingDoc(null); fetchDocuments(); }}
      />;
  }

  if (activeModule === 'Feasibility') {
      return <FeasibilityEditor onBack={() => setActiveModule(null)} />;
  }

  if (activeModule === 'Plan') {
      return <ManagementPlanEditor onBack={() => setActiveModule(null)} />;
  }

  if (activeModule === 'Monthly') {
      return <MonthlyEditor onBack={() => setActiveModule(null)} />;
  }

  if (activeModule === 'Summary') {
      return <SummaryEditor onBack={() => setActiveModule(null)} />;
  }

  return (
    <div style={{ padding: isMobile ? 12 : 24, background: '#f5f7fb', minHeight: '100%' }}>
      <div style={{ marginBottom: 16 }}>
        <Title level={isMobile ? 4 : 3} style={{ marginBottom: 4 }}>文件编辑中心</Title>
        <Text type="secondary">移动端支持快速进入文档模板与历史文档继续编辑</Text>
      </div>
      <Row gutter={[16, 16]}>
        <Col span={24}>
          <Card title="新建文档">
            <Row gutter={[12, 12]}>
              {docTypes.map(item => (
                <Col key={item.key} xs={12} sm={8} md={6} lg={4} xl={4}>
                  <Card
                    hoverable
                    onClick={() => handleModuleSelect(item.key)}
                    style={{ textAlign: 'center', cursor: 'pointer', borderRadius: 12 }}
                    styles={{ body: { padding: isMobile ? '14px 8px' : '12px' } }}
                  >
                    <div style={{ fontSize: isMobile ? 22 : 24, marginBottom: 8 }}>{item.icon}</div>
                    <div style={{ fontWeight: 500, fontSize: isMobile ? '13px' : '14px', lineHeight: 1.4 }}>{item.title}</div>
                  </Card>
                </Col>
              ))}
            </Row>
          </Card>
        </Col>
        <Col span={24}>
          <Card title="文档列表" extra={!isMobile ? <Text type="secondary">最近更新优先展示</Text> : null}>
            {isMobile ? (
              <List
                itemLayout="vertical"
                dataSource={documents}
                rowKey="id"
                pagination={{ pageSize: 6, size: 'small' }}
                locale={{ emptyText: '暂无文档记录' }}
                renderItem={(record: any) => {
                  const typeMap: any = { 'Letter': '往来公函', 'Minutes': '会议纪要', 'Feasibility': '可行性研究', 'Plan': '管理规划', 'Monthly': '项目月报', 'Summary': '总结报告' };
                  let color = 'blue';
                  if (record.module_type === 'Minutes') color = 'green';
                  if (record.module_type === 'Monthly' || record.module_type === 'Summary') color = 'red';
                  return (
                    <List.Item
                      actions={[
                        <Button key="edit" type="link" icon={<EditOutlined />} onClick={() => handleEdit(record)}>编辑</Button>,
                        <Popconfirm key="delete" title="确定删除此文档?" onConfirm={() => handleDelete(record.id)} okText="确定" cancelText="取消">
                          <Button type="link" danger icon={<DeleteOutlined />}>删除</Button>
                        </Popconfirm>,
                      ]}
                    >
                      <Space direction="vertical" size={6} style={{ width: '100%' }}>
                        <Space wrap>
                          <HistoryOutlined style={{ color: '#1677ff' }} />
                          <Text strong>{record.title}</Text>
                        </Space>
                        <Tag color={color} style={{ width: 'fit-content' }}>{typeMap[record.module_type] || record.module_type}</Tag>
                        <Text type="secondary">更新时间：{new Date(record.updated_at).toLocaleString()}</Text>
                      </Space>
                    </List.Item>
                  );
                }}
              />
            ) : (
              <Table
                dataSource={documents}
                columns={[
                  { title: '文档标题', dataIndex: 'title', key: 'title' },
                  { title: '类型', dataIndex: 'module_type', key: 'type', render: (text: string) => {
                      const typeMap: any = { 'Letter': '往来公函', 'Minutes': '会议纪要', 'Feasibility': '可行性研究', 'Plan': '管理规划', 'Monthly': '项目月报', 'Summary': '总结报告' };
                      let color = 'blue';
                      if (text === 'Minutes') color = 'green';
                      if (text === 'Monthly' || text === 'Summary') color = 'red';
                      return <Tag color={color}>{typeMap[text] || text}</Tag>;
                  }},
                  { title: '更新时间', dataIndex: 'updated_at', key: 'updated_at', render: (text: string) => new Date(text).toLocaleString() },
                  { title: '操作', key: 'action', render: (_: any, record: any) => (
                      <Space size="middle">
                          <Button type="link" icon={<EditOutlined />} onClick={() => handleEdit(record)}>编辑</Button>
                          <Popconfirm title="确定删除此文档?" onConfirm={() => handleDelete(record.id)} okText="确定" cancelText="取消">
                              <Button type="link" danger icon={<DeleteOutlined />}>删除</Button>
                          </Popconfirm>
                      </Space>
                  )}
                ]}
                rowKey="id"
                pagination={{ pageSize: 10 }}
                scroll={{ x: 720 }}
              />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default DocumentEditor;
