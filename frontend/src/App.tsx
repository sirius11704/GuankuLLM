import React from 'react';
import { BrowserRouter as Router, Routes, Route, Link, useLocation, Navigate } from 'react-router-dom';
import {
  Layout,
  Menu,
  Typography,
  Avatar,
  Space,
  Button,
  Dropdown,
  Modal,
  Form,
  Input,
  message,
  Drawer,
  Grid,
  Badge,
} from 'antd';
import {
  ProjectOutlined,
  FileOutlined,
  DatabaseOutlined,
  SearchOutlined,
  SafetyCertificateOutlined,
  BarChartOutlined,
  UserOutlined,
  DashboardOutlined,
  LogoutOutlined,
  SettingOutlined,
  LockOutlined,
  AreaChartOutlined,
  MenuOutlined,
  ReadOutlined,
  RobotOutlined,
  FolderOutlined,
} from '@ant-design/icons';
import client from './api/client';
import ErrorBoundary from './components/ErrorBoundary';
import ProjectList from './components/ProjectList';
import ProjectDetail from './components/ProjectDetail';
import SmartQuery from './components/SmartQuery';
import DatabaseModule from './components/DatabaseModule';
import DocumentEditor from './components/DocumentEditor';
import RiskSystem from './components/RiskSystem';
import PostEvaluation from './components/PostEvaluation';
import SystemSettings from './components/SystemSettings';
import TokenUsagePage from './components/TokenUsagePage';
import Login from './components/Login';
import Dashboard from './components/Dashboard';
import TrainingSystem from './components/TrainingSystem';
import AgentManagement from './components/AgentManagement';
import MyFiles from './components/MyFiles';
import FileManagement from './components/FileManagement';
import { UserProvider, useUser, UserRole } from './context/UserContext';
import AIAssistant from './components/AIAssistant';
import './App.css';

const { Header, Content, Sider } = Layout;
const { Title, Text } = Typography;
const { useBreakpoint } = Grid;

const SIDEBAR_WIDTH = 248;

const MainLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();
  const { currentUserRole, user, isAuthenticated, logout } = useUser();
  const [isPasswordModalOpen, setIsPasswordModalOpen] = React.useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);
  const [form] = Form.useForm();
  const screens = useBreakpoint();
  const isMobile = !screens.lg;

  if (!isAuthenticated) {
    return <Login />;
  }

  const handlePasswordChange = async (values: Record<string, string>) => {
    try {
      await client.post('/users/change-password', values);
      message.success('密码修改成功，请重新登录');
      setIsPasswordModalOpen(false);
      logout();
    } catch {
      message.error('修改失败，请检查旧密码是否正确');
    }
  };

  const getSelectedKey = () => {
    switch (location.pathname) {
      case '/dashboard': return '0';
      case '/': return '1';
      case '/query': return '2';
      case '/database': return '3';
      case '/documents': return '4';
      case '/risk': return '5';
      case '/evaluation': return '6';
      case '/training': return '9';
      case '/agents': return '10';
      case '/token-usage': return '8';
      case '/settings': return '7';
      case '/users': return '7';
      default: return '0';
    }
  };

  const isGuest = currentUserRole === UserRole.GUEST;

  const menuItems = [
    { key: '0', icon: <DashboardOutlined />, label: <Link to="/dashboard" onClick={() => setMobileMenuOpen(false)}>工作台</Link> },
    { key: '1', icon: <ProjectOutlined />, label: <Link to="/" onClick={() => setMobileMenuOpen(false)}>项目管理</Link> },
    { key: '2', icon: <SearchOutlined />, label: <Link to="/query" onClick={() => setMobileMenuOpen(false)}>智能查询</Link> },
    { key: '3', icon: <DatabaseOutlined />, label: <Link to="/database" onClick={() => setMobileMenuOpen(false)}>知识库</Link> },
    { key: '4', icon: <FileOutlined />, label: <Link to="/documents" onClick={() => setMobileMenuOpen(false)}>文件编辑</Link> },
    { key: '5', icon: <SafetyCertificateOutlined />, label: <Link to="/risk" onClick={() => setMobileMenuOpen(false)}>风险预警</Link> },
    ...(!isGuest ? [
      { key: '6', icon: <BarChartOutlined />, label: <Link to="/evaluation" onClick={() => setMobileMenuOpen(false)}>后评价</Link> },
      { key: '9', icon: <ReadOutlined />, label: <Link to="/training" onClick={() => setMobileMenuOpen(false)}>培训学习</Link> },
      { key: '10', icon: <RobotOutlined />, label: <Link to="/agents" onClick={() => setMobileMenuOpen(false)}>智能体</Link> },
    ] : []),
    { key: '8', icon: <AreaChartOutlined />, label: <Link to="/token-usage" onClick={() => setMobileMenuOpen(false)}>流量统计</Link> },
  ];

  if (currentUserRole === UserRole.ADMIN) {
    menuItems.push({ key: '7', icon: <SettingOutlined />, label: <Link to="/settings" onClick={() => setMobileMenuOpen(false)}>系统设置</Link> });
  }

  const userMenuItems = [
    { key: 'my-files', icon: <FolderOutlined />, label: '我的文件',
      onClick: () => window.location.href = '/my-files' },
    ...(currentUserRole === UserRole.ADMIN ? [
      { key: 'file-management', icon: <FolderOutlined />, label: '文件管理',
        onClick: () => window.location.href = '/file-management' },
    ] : []),
    { key: 'password', icon: <LockOutlined />, label: '修改密码', onClick: () => setIsPasswordModalOpen(true) },
    { key: 'logout', icon: <LogoutOutlined />, label: '退出登录', onClick: logout },
  ];

  const sideMenu = (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      {/* Brand area */}
      <div
        style={{
          height: 56,
          margin: '12px 16px 8px',
          display: 'flex',
          alignItems: 'center',
          gap: 10,
        }}
      >
        <div
          style={{
            width: 34,
            height: 34,
            borderRadius: 10,
            background: 'linear-gradient(135deg, #3b82f6 0%, #6366f1 100%)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            color: '#fff',
            fontSize: 17,
            fontWeight: 700,
            flexShrink: 0,
            boxShadow: '0 4px 12px rgba(59, 130, 246, 0.35)',
          }}
        >
          G
        </div>
        <div style={{ overflow: 'hidden' }}>
          <div style={{ color: '#f1f5f9', fontWeight: 600, fontSize: 15, lineHeight: 1.3, whiteSpace: 'nowrap' }}>
            GuankuLLM
          </div>
          <div style={{ color: '#64748b', fontSize: 11, lineHeight: 1.3 }}>
            智能工程管理平台
          </div>
        </div>
      </div>

      {/* Divider */}
      <div style={{ height: 1, margin: '0 16px 8px', background: 'rgba(255,255,255,0.06)' }} />

      {/* Menu */}
      <Menu
        theme="dark"
        selectedKeys={[getSelectedKey()]}
        mode="inline"
        items={menuItems}
        style={{
          background: 'transparent',
          borderInlineEnd: 'none',
          padding: '4px 8px',
          flex: 1,
        }}
      />
    </div>
  );

  return (
    <Layout style={{ minHeight: '100vh' }}>
      {!isMobile ? (
        <Sider
          width={SIDEBAR_WIDTH}
          style={{
            background: '#0f172a',
            boxShadow: '1px 0 0 0 rgba(255,255,255,0.04)',
          }}
        >
          {sideMenu}
        </Sider>
      ) : (
        <Drawer
          title={null}
          placement="left"
          open={mobileMenuOpen}
          onClose={() => setMobileMenuOpen(false)}
          styles={{
            body: { padding: 0, background: '#0f172a' },
            header: { display: 'none' },
          }}
          width={280}
          closeIcon={null}
          extra={
            <Button
              type="text"
              icon={<MenuOutlined style={{ color: '#94a3b8' }} />}
              onClick={() => setMobileMenuOpen(false)}
            />
          }
        >
          {sideMenu}
        </Drawer>
      )}

      <Layout className="site-layout">
        <Header
          className="glass-header"
          style={{
            padding: isMobile ? '0 12px' : '0 24px',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            position: 'sticky',
            top: 0,
            zIndex: 100,
            height: 56,
            gap: 12,
          }}
        >
          <Space size={isMobile ? 8 : 12} style={{ minWidth: 0, flex: 1 }}>
            {isMobile && (
              <Button type="text" icon={<MenuOutlined />} onClick={() => setMobileMenuOpen(true)} />
            )}
            <div style={{ minWidth: 0 }}>
              <Title level={isMobile ? 5 : 4} style={{ margin: 0, lineHeight: 1.2, color: '#1f2937' }} ellipsis>
                工程项目智能化管理系统
              </Title>
            </div>
          </Space>

          <Dropdown menu={{ items: userMenuItems }} trigger={['click']}>
            <Space
              style={{
                cursor: 'pointer',
                minWidth: 0,
                maxWidth: isMobile ? 170 : 'none',
                padding: '4px 12px 4px 4px',
                borderRadius: 28,
                background: 'rgba(0,0,0,0.03)',
                transition: 'background 0.15s',
              }}
            >
              <Badge dot status="success" offset={[-2, 28]}>
                <Avatar
                  icon={<UserOutlined />}
                  style={{
                    backgroundColor: '#3b82f6',
                    flexShrink: 0,
                    boxShadow: '0 2px 6px rgba(59,130,246,0.3)',
                  }}
                />
              </Badge>
              <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
                <Text strong ellipsis style={{ maxWidth: isMobile ? 100 : 160, fontSize: 13 }}>
                  {user?.full_name || 'User'}
                </Text>
                {!isMobile && (
                  <Text type="secondary" style={{ fontSize: 11 }}>{currentUserRole}</Text>
                )}
              </div>
            </Space>
          </Dropdown>
        </Header>

        <Content
          style={{
            margin: isMobile ? '10px 6px' : '20px 16px',
            overflow: 'initial',
          }}
        >
          <div
            className="site-layout-background"
            style={{
              padding: isMobile ? 14 : 24,
              minHeight: isMobile ? 'calc(100vh - 110px)' : 520,
              borderRadius: 14,
              display: 'flex',
              flexDirection: 'column',
              boxShadow: '0 1px 3px rgba(0,0,0,0.03)',
            }}
          >
            <div style={{ flex: 1, minWidth: 0 }}>
              <ErrorBoundary>
                {children}
              </ErrorBoundary>
            </div>
            {location.pathname !== '/dashboard' && <AIAssistant />}
            {/* Footer */}
            <div
              style={{
                textAlign: 'center',
                marginTop: isMobile ? 20 : 32,
                paddingTop: 16,
                borderTop: '1px solid #f3f4f6',
                color: '#9ca3af',
                fontSize: 11,
              }}
            >
              <div>©2026 GuankuLLM Engineering Consulting System</div>
              <div style={{ marginTop: 6 }}>
                <Space
                  orientation={isMobile ? 'vertical' : 'horizontal'}
                  size={isMobile ? 2 : 6}
                  split={isMobile ? undefined : <span style={{ color: '#d1d5db' }}>|</span>}
                >
                  <span>ICP备案号：京ICP备2026000667号-1</span>
                  <span>
                    <img
                      src="https://www.beian.gov.cn/img/ghs.png"
                      alt=""
                      style={{ height: 14, marginRight: 3, verticalAlign: 'middle' }}
                    />
                    公安备案号：京公网安备11011202101507号
                  </span>
                </Space>
              </div>
            </div>
          </div>
        </Content>
      </Layout>

      <Modal
        title="修改密码"
        open={isPasswordModalOpen}
        onCancel={() => setIsPasswordModalOpen(false)}
        footer={null}
        width={isMobile ? '92vw' : 440}
      >
        <Form form={form} onFinish={handlePasswordChange} layout="vertical">
          <Form.Item name="old_password" label="旧密码" rules={[{ required: true, message: '请输入旧密码' }]}>
            <Input.Password />
          </Form.Item>
          <Form.Item
            name="new_password"
            label="新密码"
            rules={[
              { required: true, message: '请输入新密码' },
              { min: 6, message: '密码长度至少6位' },
            ]}
          >
            <Input.Password />
          </Form.Item>
          <Form.Item
            name="confirm_password"
            label="确认新密码"
            dependencies={['new_password']}
            rules={[
              { required: true, message: '请确认新密码' },
              ({ getFieldValue }) => ({
                validator(_: unknown, value: string) {
                  if (!value || getFieldValue('new_password') === value) {
                    return Promise.resolve();
                  }
                  return Promise.reject(new Error('两次输入的密码不一致'));
                },
              }),
            ]}
          >
            <Input.Password />
          </Form.Item>
          <Form.Item style={{ marginBottom: 0 }}>
            <Button type="primary" htmlType="submit" block>
              确认修改
            </Button>
          </Form.Item>
        </Form>
      </Modal>
    </Layout>
  );
};

const App: React.FC = () => {
  return (
    <UserProvider>
      <Router>
        <MainLayout>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/" element={<ProjectList />} />
            <Route path="/projects/:id" element={<ProjectDetail />} />
            <Route path="/query" element={<SmartQuery />} />
            <Route path="/database" element={<DatabaseModule />} />
            <Route path="/documents" element={<DocumentEditor />} />
            <Route path="/risk" element={<RiskSystem />} />
            <Route path="/evaluation" element={<PostEvaluation />} />
            <Route path="/training" element={<TrainingSystem />} />
            <Route path="/agents" element={<AgentManagement />} />
            <Route path="/my-files" element={<MyFiles />} />
            <Route path="/file-management" element={<FileManagement />} />
            <Route path="/token-usage" element={<TokenUsagePage />} />
            <Route path="/test-features" element={<Navigate to="/token-usage" replace />} />
            <Route path="/settings" element={<SystemSettings />} />
            <Route path="/users" element={<Navigate to="/settings" replace />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Routes>
        </MainLayout>
      </Router>
    </UserProvider>
  );
};

export default App;
