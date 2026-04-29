import React, { useState } from 'react';
import { Form, Input, Button, Card, Typography, message, Space, Grid } from 'antd';
import { UserOutlined, LockOutlined, LoginOutlined, MobileOutlined } from '@ant-design/icons';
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
  }, []);

  const onFinish = async (values: any) => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      params.append('username', values.username);
      params.append('password', values.password);

      const res = await client.post('/auth/login', params, {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      });

      const { access_token, user_id, role, full_name } = res.data;

      login(access_token, {
        id: user_id,
        username: values.username,
        role: role,
        full_name: full_name,
      });

      message.success('登录成功');
      navigate('/dashboard');
    } catch (err: any) {
      console.error(err);
      const detail = err.response?.data?.detail;
      const msg = typeof detail === 'string' ? detail : JSON.stringify(detail);
      message.error(`登录失败: ${msg || '请检查用户名或密码'}`);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        position: 'relative',
        minHeight: '100vh',
        width: '100vw',
        overflow: 'hidden',
        background: '#0b1831',
      }}
    >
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
          filter: isMobile ? 'blur(2px)' : 'blur(4px)',
          transform: 'scale(1.05)',
          zIndex: 0,
        }}
      />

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
          background: 'linear-gradient(180deg, rgba(4,16,40,0.45) 0%, rgba(4,16,40,0.28) 100%)',
        }}
      >
        <Card
          style={{
            width: '100%',
            maxWidth: isMobile ? 420 : 430,
            boxShadow: '0 18px 48px rgba(0,0,0,0.22)',
            borderRadius: 20,
            border: '1px solid rgba(255,255,255,0.18)',
            backdropFilter: 'blur(10px)',
            background: 'rgba(255,255,255,0.94)',
          }}
          styles={{ body: { padding: isMobile ? 20 : 32 } }}
        >
          <div style={{ textAlign: 'center', marginBottom: isMobile ? 20 : 28 }}>
            <div
              style={{
                width: isMobile ? 64 : 76,
                height: isMobile ? 64 : 76,
                margin: '0 auto 16px',
                borderRadius: '50%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                background: 'linear-gradient(135deg, #1677ff 0%, #36cfc9 100%)',
                color: '#fff',
                fontSize: isMobile ? 30 : 34,
                boxShadow: '0 10px 24px rgba(22,119,255,0.3)',
              }}
            >
              <LoginOutlined />
            </div>
            <Title level={isMobile ? 4 : 3} style={{ marginBottom: 8 }}>
              项目全过程咨询服务平台
            </Title>
            <Paragraph type="secondary" style={{ marginBottom: 8 }}>
              支持 PC 与手机浏览器访问的统一登录入口
            </Paragraph>
            {isMobile && (
              <Space size={6} style={{ color: '#1677ff' }}>
                <MobileOutlined />
                <Text style={{ color: '#1677ff' }}>当前为移动端优化界面</Text>
              </Space>
            )}
          </div>

          <Form name="login" onFinish={onFinish} size="large" layout="vertical">
            <Form.Item label="用户名" name="username" rules={[{ required: true, message: '请输入用户名!' }]}> 
              <Input prefix={<UserOutlined />} placeholder="请输入用户名" autoComplete="username" />
            </Form.Item>

            <Form.Item label="密码" name="password" rules={[{ required: true, message: '请输入密码!' }]}> 
              <Input.Password prefix={<LockOutlined />} placeholder="请输入密码" autoComplete="current-password" />
            </Form.Item>

            <Form.Item style={{ marginBottom: 12 }}>
              <Button type="primary" htmlType="submit" block loading={loading} style={{ height: isMobile ? 46 : 44, borderRadius: 10 }}>
                登录系统
              </Button>
            </Form.Item>

            <div style={{ textAlign: 'center' }}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                如需账号请联系系统管理员
              </Text>
            </div>
          </Form>
        </Card>

        <div
          style={{
            position: 'absolute',
            bottom: isMobile ? 12 : 24,
            left: 16,
            right: 16,
            textAlign: 'center',
            color: 'rgba(255, 255, 255, 0.92)',
            fontSize: '12px',
            textShadow: '0 1px 2px rgba(0,0,0,0.3)',
            lineHeight: 1.8,
          }}
        >
          <div>©2026 GuankuLLM Engineering Consulting System</div>
          <Space direction={isMobile ? 'vertical' : 'horizontal'} size={isMobile ? 2 : 8} split={isMobile ? undefined : <span>|</span>}>
            <span>ICP备案号：京ICP备2026000667号-1</span>
            <span>
              <img src="https://img.alicdn.com/tfs/TB1..50QpXXXXX7XpXXXXXXXXXX-40-40.png" alt="" style={{ height: 16, marginRight: 4, verticalAlign: 'middle' }} />
              公安备案号：京公网安备11011202101507号
            </span>
          </Space>
        </div>
      </div>
    </div>
  );
};

export default Login;
