import React, { useEffect, useState } from 'react';
import { Card, Button, Tag, message, Space, Typography, Alert, Descriptions } from 'antd';
import { LinkOutlined, ReloadOutlined, DisconnectOutlined } from '@ant-design/icons';
import client from '../api/client';

const { Title, Text } = Typography;

interface BindingStatus {
  bound: boolean;
  wecom_user_id?: string;
  wecom_name?: string;
  bound_at?: string;
  last_active?: string;
}

const WeComBindingWidget: React.FC = () => {
  const [status, setStatus] = useState<BindingStatus | null>(null);
  const [code, setCode] = useState<string>('');
  const [loading, setLoading] = useState(false);

  const fetchStatus = async () => {
    try { const res = await client.get('/wecom/binding/status'); setStatus(res.data); } catch {}
  };

  useEffect(() => { fetchStatus(); }, []);

  const generateCode = async () => {
    setLoading(true);
    try {
      const res = await client.post('/wecom/binding/generate-code');
      setCode(res.data.code);
      message.success('绑定码已生成，5分钟内有效');
    } catch (e: any) { message.error(e.response?.data?.detail || '生成失败'); }
    finally { setLoading(false); }
  };

  const unbind = async () => {
    setLoading(true);
    try {
      await client.post('/wecom/binding/unbind');
      setStatus({ bound: false }); setCode('');
      message.success('已解绑');
    } catch (e: any) { message.error(e.response?.data?.detail || '解绑失败'); }
    finally { setLoading(false); }
  };

  return (
    <Card
      title={<Space><LinkOutlined />企业微信绑定</Space>}
      extra={<Button size="small" icon={<ReloadOutlined />} onClick={fetchStatus}>刷新</Button>}
      variant="borderless"
      style={{ marginBottom: 16 }}
    >
      {status?.bound ? (
        <>
          <Alert type="success" showIcon message="已绑定企业微信" description="可通过企业微信智能机器人与系统交互" style={{ marginBottom: 12 }} />
          <Descriptions size="small" column={2}>
            <Descriptions.Item label="企微用户">{status.wecom_user_id}</Descriptions.Item>
            <Descriptions.Item label="最后活跃">{status.last_active ? new Date(status.last_active).toLocaleString() : '-'}</Descriptions.Item>
          </Descriptions>
          <Button danger size="small" icon={<DisconnectOutlined />} loading={loading} onClick={unbind} style={{ marginTop: 8 }}>解绑</Button>
        </>
      ) : (
        <>
          <Alert type="info" showIcon message="未绑定" description="生成绑定码，在企业微信智能机器人中发送该码完成绑定" style={{ marginBottom: 12 }} />
          <Space direction="vertical" align="center" style={{ width: '100%' }}>
            <Button type="primary" size="large" icon={<LinkOutlined />} loading={loading} onClick={generateCode}>生成绑定码</Button>
            {code && (
              <div style={{ textAlign: 'center', padding: 12, background: '#f6ffed', borderRadius: 8, border: '2px solid #52c41a' }}>
                <Text type="secondary">在企业微信中发送:</Text>
                <br/>
                <Text code copyable style={{ fontSize: 28, fontWeight: 'bold', letterSpacing: 4, userSelect: 'all' }}>{code}</Text>
                <br/>
                <Text type="secondary" style={{ fontSize: 11 }}>有效期 5 分钟</Text>
              </div>
            )}
          </Space>
        </>
      )}
    </Card>
  );
};

export default WeComBindingWidget;
