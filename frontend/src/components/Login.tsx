import React, { useState } from 'react';
import { Form, Input, Button, Card, Typography, message, Space, Grid } from 'antd';
import { UserOutlined, LockOutlined, MobileOutlined, ThunderboltOutlined } from '@ant-design/icons';
import client from '../api/client';
import { useUser } from '../context/UserContext';
import { useNavigate } from 'react-router-dom';
import loginBg from '../assets/login_bg.png';

const { Title, Text, Paragraph } = Typography;
const { useBreakpoint } = Grid;

const Login: React.FC = () => {
  const [loading, setLoading] = useState(false);
  const { login, logout } = useUser();
  const navigate = useNavigate();
  const screens = useBreakpoint();
  const isMobile = !screens.md;

  React.useEffect(() => {
    logout();
    localStorage.removeItem('token');
    localStorage.removeItem('user');
  }, [logout]);

  const onFinish = async (values: Record<string, string>) => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.append('username', values.username);
      params.append('password', values.password);

      const res = await client.post('/auth/login', params, {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      });

      const { access_token, user_id, role, full_name, notes, must_change_password } = res.data;

      login(access_token, {
        id: user_id, username: values.username, role: role,
        full_name: full_name, notes: notes || '', must_change_password: !!must_change_password,
      });

      message.success('登录成功');
      navigate('/dashboard');
    } catch (err: unknown) {
      const detail =
        err instanceof Error
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : undefined;
      const msg = typeof detail === 'string' ? detail : '';
      message.error(`登录失败: ${msg || '请检查用户名或密码'}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      className="animated-gradient-bg"
      style={{
        position: 'relative',
        minHeight: '100vh',
        width: '100vw',
        overflow: 'hidden',
      }}
    >
      {/* Background image overlay */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundImage: `url(${loginBg})`,
          backgroundSize: 'cover',
          backgroundPosition: 'center',
          opacity: 0.25,
          transform: 'scale(1.05)',
          zIndex: 0,
        }}
      />

      {/* Decorative glow */}
      <div
        style={{
          position: 'absolute',
          top: '-30%',
          left: '50%',
          transform: 'translateX(-50%)',
          width: isMobile ? 300 : 600,
          height: isMobile ? 300 : 500,
          background: 'radial-gradient(circle, rgba(59,130,246,0.25) 0%, transparent 70%)',
          zIndex: 0,
          pointerEvents: 'none',
        }}
      />

      {/* Content */}
      <div
        style={{
          position: 'relative',
          zIndex: 1,
          minHeight: '100vh',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'center',
          alignItems: 'center',
          padding: isMobile ? '20px 16px 88px' : '32px 24px 96px',
        }}
      >
        <Card
          className="entrance-slide-up"
          style={{
            width: '100%',
            maxWidth: 410,
            boxShadow: '0 24px 64px rgba(0,0,0,0.25), 0 0 0 1px rgba(255,255,255,0.1)',
            borderRadius: 20,
            backdropFilter: 'blur(24px) saturate(180%)',
            WebkitBackdropFilter: 'blur(24px) saturate(180%)',
            background: 'rgba(255,255,255,0.93)',
            border: '1px solid rgba(255,255,255,0.2)',
          }}
          styles={{ body: { padding: isMobile ? 24 : 36 } }}
        >
          {/* Brand */}
          <div style={{ textAlign: 'center', marginBottom: isMobile ? 22 : 30 }}>
            <div
              style={{
                width: isMobile ? 68 : 80,
                height: isMobile ? 68 : 80,
                margin: '0 auto 18px',
                borderRadius: 20,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                background: 'linear-gradient(135deg, #3b82f6 0%, #6366f1 100%)',
                color: '#fff',
                fontSize: isMobile ? 30 : 36,
                boxShadow: '0 12px 28px rgba(59,130,246,0.35), 0 0 0 8px rgba(59,130,246,0.06)',
              }}
            >
              <ThunderboltOutlined />
            </div>

            <Title
              level={isMobile ? 4 : 3}
              style={{
                marginBottom: 6,
                fontWeight: 700,
                background: 'linear-gradient(135deg, #1e293b 0%, #3b82f6 100%)',
                WebkitBackgroundClip: 'text',
                WebkitTextFillColor: 'transparent',
                backgroundClip: 'text',
              }}
            >
              项目全过程咨询服务平台
            </Title>
            <Paragraph type="secondary" style={{ marginBottom: 6, fontSize: 14 }}>
              支持 PC 与手机浏览器访问的统一登录入口
            </Paragraph>
            {isMobile && (
              <Space size={6} style={{ color: '#3b82f6' }}>
                <MobileOutlined />
                <Text style={{ color: '#3b82f6', fontSize: 13 }}>当前为移动端优化界面</Text>
              </Space>
            )}
          </div>

          <Form name="login" onFinish={onFinish} size="large" layout="vertical">
            <Form.Item
              label="用户名"
              name="username"
              rules={[{ required: true, message: '请输入用户名!' }]}
              style={{ marginBottom: 20 }}
            >
              <Input
                prefix={<UserOutlined style={{ color: '#94a3b8' }} />}
                placeholder="请输入用户名"
                autoComplete="username"
                style={{ height: 44, borderRadius: 10 }}
              />
            </Form.Item>

            <Form.Item
              label="密码"
              name="password"
              rules={[{ required: true, message: '请输入密码!' }]}
              style={{ marginBottom: 24 }}
            >
              <Input.Password
                prefix={<LockOutlined style={{ color: '#94a3b8' }} />}
                placeholder="请输入密码"
                autoComplete="current-password"
                style={{ height: 44, borderRadius: 10 }}
              />
            </Form.Item>

            <Form.Item style={{ marginBottom: 14 }}>
              <Button
                type="primary"
                htmlType="submit"
                block
                loading={loading}
                style={{
                  height: 46,
                  borderRadius: 12,
                  fontWeight: 600,
                  fontSize: 15,
                  background: 'linear-gradient(135deg, #3b82f6 0%, #6366f1 100%)',
                  border: 'none',
                  boxShadow: '0 4px 14px rgba(59,130,246,0.4)',
                }}
              >
                登录系统
              </Button>
            </Form.Item>

            <div style={{ textAlign: 'center' }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                如需账号请联系系统管理员
              </Text>
            </div>
          </Form>

          <div
            style={{
              marginTop: 20,
              paddingTop: 16,
              borderTop: '1px solid #f1f5f9',
              textAlign: 'center',
            }}
          >
            <Text style={{ fontSize: 11, color: '#94a3b8' }}>Powered by GuankuLLM Platform</Text>
          </div>
        </Card>

        {/* Footer */}
        <div
          style={{
            position: 'absolute',
            bottom: isMobile ? 12 : 20,
            left: 16,
            right: 16,
            textAlign: 'center',
            color: 'rgba(255, 255, 255, 0.85)',
            fontSize: 11,
            lineHeight: 1.8,
          }}
        >
          <div>©2026 管理工作台</div>
          <Space
            orientation={isMobile ? 'vertical' : 'horizontal'}
            size={isMobile ? 2 : 8}
            split={isMobile ? undefined : <span>|</span>}
          >
            <span>ICP备案号：京ICP备2026000667号-1</span>
            <span>
              <img
                src="https://img.alicdn.com/tfs/TB1..50QpXXXXX7XpXXXXXXXXXX-40-40.png"
                alt=""
                style={{ height: 14, marginRight: 3, verticalAlign: 'middle' }}
              />
              公安备案号：京公网安备11011202101507号
            </span>
          </Space>
        </div>
      </div>
    </div>
  );
};

export default Login;
