import React from 'react';
import { BrowserRouter as Router, Routes, Route, Link, useLocation, useNavigate, Navigate } from 'react-router-dom';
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
  DatabaseOutlined,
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
  LinkOutlined,
  ScheduleOutlined,
  HomeOutlined,
  TeamOutlined,
  BellOutlined,
  FolderOutlined,
  KeyOutlined,
} from '@ant-design/icons';
import client from './api/client';
import ErrorBoundary from './components/ErrorBoundary';
import ProjectList from './components/ProjectList';
import ProjectDetail from './components/ProjectDetail';
import DatabaseModule from './components/DatabaseModule';
import RiskSystem from './components/RiskSystem';
import PostEvaluation from './components/PostEvaluation';
import SystemSettings from './components/SystemSettings';
import TokenUsagePage from './components/TokenUsagePage';
import HermesControl from './components/HermesControl';
import HermesMonitor from './components/HermesMonitor';
import Login from './components/Login';
import ForcePasswordChange from './components/ForcePasswordChange';
import OnboardingForm from './components/OnboardingForm';
import Dashboard from './components/Dashboard';
import Workspace from './components/Workspace';
import PersonnelManagement from './components/PersonnelDirectory';
import TrainingSystem from './components/TrainingSystem';
import DocumentGovernance from './components/DocumentGovernance';
import MyFiles from './components/MyFiles';
import FeishuPushSubscriptions from './components/FeishuPushSubscriptions';
import { UserProvider, useUser, UserRole, ROLE_LABELS } from './context/UserContext';
import AIAssistant from './components/AIAssistant';
import './App.css';

const { Header, Content, Sider } = Layout;
const { Title, Text } = Typography;
const { useBreakpoint } = Grid;

const SIDEBAR_WIDTH = 248;

const MainLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const location = useLocation();
  const navigate = useNavigate();
  const { currentUserRole, user, isAuthenticated, logout } = useUser();
  const [isPasswordModalOpen, setIsPasswordModalOpen] = React.useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = React.useState(false);
  const [form] = Form.useForm();
  const screens = useBreakpoint();
  const isMobile = !screens.lg;

  if (location.pathname.startsWith('/onboarding/')) {
    return <>{children}</>;
  }

  if (!isAuthenticated) {
    return <Login />;
  }
  if (user?.must_change_password) {
    return <ForcePasswordChange />;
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
      case '/workspace': return 'workspace';
      case '/': return '1';
      case '/database': return '3';
      case '/feishu-push': return 'feishu-push';
      case '/risk': return '5';
      case '/evaluation': return '6';
      case '/training': return '9';
      case '/my-files': return 'my-files';
      case '/document-governance': return 'document-governance';
      case '/token-usage': return '8';
      case '/hermes-monitor': return 'hermes-monitor';
      case '/hermes-control': return 'hermes-control';
      case '/settings': return '7';
      case '/users': return '7';
      default: return 'workspace';
    }
  };

  const isAdmin = currentUserRole === UserRole.ADMIN;
  const isSenior = currentUserRole === UserRole.PROJECT_MANAGER;
  const isCompanyLeader = currentUserRole === UserRole.COMPANY_LEADER;
  const canUseFull = isAdmin || isSenior || isCompanyLeader;
  const roleLabel = ROLE_LABELS[currentUserRole] || currentUserRole;

  const menuItems = [
    // 首页 section — only for Senior Admin and above
    ...(canUseFull ? [
      {
        type: 'group' as const,
        key: 'group-home',
        label: <span style={{ color: '#f59e0b', fontSize: 11, fontWeight: 600, letterSpacing: 2 }}>首 页</span>,
        children: [
          { key: '0', icon: <HomeOutlined />, label: <Link to="/dashboard" onClick={() => setMobileMenuOpen(false)}>系统总览</Link> },
        ],
      },
    ] : []),
    // 工作台 section — all users
    {
      type: 'group' as const,
      key: 'group-workspace',
      label: <span style={{ color: '#00d4ff', fontSize: 11, fontWeight: 600, letterSpacing: 2 }}>工作台</span>,
      children: [
        { key: 'workspace', icon: <ScheduleOutlined />, label: <Link to="/workspace" onClick={() => setMobileMenuOpen(false)}>工作台</Link> },
        { key: '1', icon: <ProjectOutlined />, label: <Link to="/projects" onClick={() => setMobileMenuOpen(false)}>项目管理</Link> },
        { key: '3', icon: <DatabaseOutlined />, label: <Link to="/database" onClick={() => setMobileMenuOpen(false)}>知识库</Link> },
        { key: 'feishu-push', icon: <BellOutlined />, label: <Link to="/feishu-push" onClick={() => setMobileMenuOpen(false)}>飞书推送</Link> },
        { key: '5', icon: <SafetyCertificateOutlined />, label: <Link to="/risk" onClick={() => setMobileMenuOpen(false)}>风险预警</Link> },
        ...(canUseFull ? [
          { key: 'personnel', icon: <TeamOutlined />, label: <Link to="/personnel" onClick={() => setMobileMenuOpen(false)}>人员管理</Link> },
        ] : []),
        ...(canUseFull ? [
          { key: '6', icon: <BarChartOutlined />, label: <Link to="/evaluation" onClick={() => setMobileMenuOpen(false)}>后评价</Link> },
          { key: '9', icon: <ReadOutlined />, label: <Link to="/training" onClick={() => setMobileMenuOpen(false)}>培训学习</Link> },
        ] : []),
        ...(isAdmin ? [
          { key: '8', icon: <AreaChartOutlined />, label: <Link to="/token-usage" onClick={() => setMobileMenuOpen(false)}>流量统计</Link> },
          { key: '7', icon: <SettingOutlined />, label: <Link to="/settings" onClick={() => setMobileMenuOpen(false)}>系统设置</Link> },
        ] : []),
      ],
    },
    // Hermes 中心 — admin only
    ...(isAdmin ? [
      {
        type: 'group' as const,
        key: 'group-hermes',
        label: <span style={{ color: '#6366f1', fontSize: 11, fontWeight: 600, letterSpacing: 2 }}>Hermes 中心</span>,
        children: [
          { key: 'hermes-monitor', icon: <DashboardOutlined />, label: <Link to="/hermes-monitor" onClick={() => setMobileMenuOpen(false)}>Hermes 监控</Link> },
          { key: 'hermes-control', icon: <RobotOutlined />, label: <Link to="/hermes-control" onClick={() => setMobileMenuOpen(false)}>通道管理</Link> },
        ],
      },
    ] : []),
  ];

  const userMenuItems = [
    {
      key: 'my-files', icon: <FolderOutlined />, label: '我的文件',
      onClick: () => navigate('/my-files'),
    },
    ...(isAdmin ? [
      {
        key: 'document-governance', icon: <KeyOutlined />, label: '文号管理',
        onClick: () => navigate('/document-governance'),
      },
    ] : []),
    { key: 'feishu-push', icon: <BellOutlined />, label: '飞书推送', onClick: () => navigate('/feishu-push') },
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
            管理工作台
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
                  <Text type="secondary" style={{ fontSize: 11 }}>{user?.notes || roleLabel}</Text>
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
              <div>©2026 管理工作台</div>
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

// HomeRedirect: routes based on role — 高级管理员及以上默认进首页，其余进工作台
const HomeRedirect: React.FC = () => {
  const { currentUserRole } = useUser();
  const isAdmin = currentUserRole === UserRole.ADMIN;
  const isSenior = currentUserRole === UserRole.PROJECT_MANAGER;
  const isCompanyLeader = currentUserRole === UserRole.COMPANY_LEADER;
  if (isAdmin || isSenior || isCompanyLeader) {
    return <Navigate to="/dashboard" replace />;
  }
  return <Navigate to="/workspace" replace />;
};

const AdminOnly: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { currentUserRole } = useUser();
  return currentUserRole === UserRole.ADMIN ? <>{children}</> : <Navigate to="/workspace" replace />;
};

const App: React.FC = () => {
  return (
    <UserProvider>
      <Router>
        <MainLayout>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/onboarding/:token" element={<OnboardingForm />} />
            <Route path="/" element={<HomeRedirect />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/workspace" element={<Workspace />} />
            <Route path="/personnel" element={<PersonnelManagement />} />
            <Route path="/projects" element={<ProjectList />} />
            <Route path="/projects/:id" element={<ProjectDetail />} />
            <Route path="/database" element={<DatabaseModule />} />
            <Route path="/risk" element={<RiskSystem />} />
            <Route path="/evaluation" element={<PostEvaluation />} />
            <Route path="/training" element={<TrainingSystem />} />
            <Route path="/my-files" element={<MyFiles />} />
            <Route path="/document-governance" element={<AdminOnly><DocumentGovernance /></AdminOnly>} />
            <Route path="/feishu-push" element={<FeishuPushSubscriptions />} />
            <Route path="/token-usage" element={<TokenUsagePage />} />
            <Route path="/hermes-control" element={<HermesControl />} />
            <Route path="/hermes-monitor" element={<HermesMonitor />} />
            <Route path="/settings" element={<SystemSettings />} />
            <Route path="/users" element={<Navigate to="/settings" replace />} />
            <Route path="*" element={<HomeRedirect />} />
          </Routes>
        </MainLayout>
      </Router>
    </UserProvider>
  );
};

export default App;
