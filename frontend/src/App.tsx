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
import { UserProvider, useUser, UserRole } from './context/UserContext';
import AIAssistant from './components/AIAssistant';

const { Header, Content, Sider } = Layout;
const { Title, Text } = Typography;
const { useBreakpoint } = Grid;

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

  const handlePasswordChange = async (values: any) => {
    try {
      await client.post('/users/change-password', values);
      message.success('密码修改成功，请重新登录');
      setIsPasswordModalOpen(false);
      logout();
    } catch (error) {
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
    ...(!isGuest ? [{ key: '6', icon: <BarChartOutlined />, label: <Link to="/evaluation" onClick={() => setMobileMenuOpen(false)}>后评价</Link> }] : []),
    ...(!isGuest ? [{ key: '9', icon: <ReadOutlined />, label: <Link to="/training" onClick={() => setMobileMenuOpen(false)}>培训与学习</Link> }] : []),
    { key: '8', icon: <AreaChartOutlined />, label: <Link to="/token-usage" onClick={() => setMobileMenuOpen(false)}>流量统计</Link> },
  ];

  if (currentUserRole === UserRole.ADMIN) {
    menuItems.push({ key: '7', icon: <SettingOutlined />, label: <Link to="/settings" onClick={() => setMobileMenuOpen(false)}>系统设置</Link> });
  }

  const userMenuItems = [
    { key: 'password', icon: <LockOutlined />, label: '修改密码', onClick: () => setIsPasswordModalOpen(true) },
    { key: 'logout', icon: <LogoutOutlined />, label: '退出登录', onClick: logout },
  ];

  const sideMenu = (
    <>
      <div
        style={{
          height: 64,
          margin: 16,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          borderRadius: 12,
          background: 'rgba(255,255,255,0.08)',
        }}
      >
        <Title level={4} style={{ color: 'white', margin: 0, fontSize: isMobile ? 18 : undefined }}>
          系统功能
        </Title>
      </div>
      <Menu theme="dark" selectedKeys={[getSelectedKey()]} mode="inline" items={menuItems} />
    </>
  );

  return (
    <Layout style={{ minHeight: '100vh' }}>
      {!isMobile ? (
        <Sider width={220} style={{ boxShadow: '2px 0 8px 0 rgba(29,35,41,.05)' }}>
          {sideMenu}
        </Sider>
      ) : (
        <Drawer
          title="系统导航"
          placement="left"
          open={mobileMenuOpen}
          onClose={() => setMobileMenuOpen(false)}
          bodyStyle={{ padding: 0, background: '#001529' }}
          headerStyle={{ padding: '16px 20px' }}
          width={280}
        >
          {sideMenu}
        </Drawer>
      )}

      <Layout className="site-layout">
        <Header
          style={{
            padding: isMobile ? '0 12px' : '0 24px',
            background: '#fff',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            boxShadow: '0 1px 4px rgba(0,21,41,.08)',
            position: 'sticky',
            top: 0,
            zIndex: 100,
            gap: 12,
          }}
        >
          <Space size={isMobile ? 8 : 12} style={{ minWidth: 0, flex: 1 }}>
            {isMobile && (
              <Button type="text" icon={<MenuOutlined />} onClick={() => setMobileMenuOpen(true)} />
            )}
            <div style={{ minWidth: 0 }}>
              <Title level={isMobile ? 5 : 4} style={{ margin: 0, lineHeight: 1.2 }} ellipsis>
                工程项目智能化管理系统
              </Title>
              {isMobile && <Text type="secondary" style={{ fontSize: 12 }}>移动端自适应界面</Text>}
            </div>
          </Space>
          <Dropdown menu={{ items: userMenuItems }} trigger={['click']}>
            <Space style={{ cursor: 'pointer', minWidth: 0, maxWidth: isMobile ? 170 : 'none' }}>
              <Avatar icon={<UserOutlined />} style={{ backgroundColor: '#1890ff', flexShrink: 0 }} />
              <div style={{ display: 'flex', flexDirection: 'column', minWidth: 0 }}>
                <Text strong ellipsis style={{ maxWidth: isMobile ? 100 : 180 }}>{user?.full_name || 'User'}</Text>
                {!isMobile && <Text type="secondary">{currentUserRole}</Text>}
              </div>
            </Space>
          </Dropdown>
        </Header>

        <Content style={{ margin: isMobile ? '12px 8px' : '24px 16px', overflow: 'initial' }}>
          <div
            style={{
              padding: isMobile ? 12 : 24,
              minHeight: isMobile ? 'calc(100vh - 120px)' : 520,
              background: '#fff',
              borderRadius: 12,
              display: 'flex',
              flexDirection: 'column',
            }}
          >
            <div style={{ flex: 1, minWidth: 0 }}>
              <ErrorBoundary>
                {children}
              </ErrorBoundary>
            </div>
            {location.pathname !== '/dashboard' && <AIAssistant />}
            <div
              style={{
                textAlign: 'center',
                marginTop: isMobile ? 24 : 40,
                paddingTop: 20,
                borderTop: '1px solid #f0f0f0',
                color: '#8c8c8c',
                fontSize: '12px',
              }}
            >
              <div>©2026 GuankuLLM Engineering Consulting System</div>
              <div style={{ marginTop: 8 }}>
                <Space direction={isMobile ? 'vertical' : 'horizontal'} size={isMobile ? 4 : 8} split={isMobile ? undefined : <span>|</span>}>
                  <span>ICP备案号：京ICP备2026000667号-1</span>
                  <span>
                    <img src="https://www.beian.gov.cn/img/ghs.png" alt="" style={{ height: 16, marginRight: 4, verticalAlign: 'middle' }} />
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
        width={isMobile ? '92vw' : 520}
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
                validator(_, value) {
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
          <Form.Item>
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
