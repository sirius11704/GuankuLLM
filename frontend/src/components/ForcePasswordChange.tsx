import React from 'react';
import { Button, Card, Form, Input, Typography, message } from 'antd';
import client from '../api/client';
import { useUser } from '../context/UserContext';

const ForcePasswordChange: React.FC = () => {
  const { logout } = useUser();
  const submit = async (v: { old_password: string; new_password: string; confirm: string }) => {
    if (v.new_password !== v.confirm) return message.error('两次输入的新密码不一致');
    try { await client.post('/users/change-password', { old_password: v.old_password, new_password: v.new_password }); message.success('密码已更新，请使用新密码重新登录'); logout(); }
    catch (e: any) { message.error(e?.response?.data?.detail || '密码修改失败'); }
  };
  return <div style={{minHeight:'100vh',display:'grid',placeItems:'center',background:'#f5f7fb',padding:24}}><Card style={{width:420}}><Typography.Title level={3}>首次登录，请修改密码</Typography.Title><Typography.Paragraph type="secondary">为保障账号安全，必须先设置仅您本人知晓的新密码。</Typography.Paragraph><Form layout="vertical" onFinish={submit}><Form.Item label="初始密码" name="old_password" rules={[{required:true}]}><Input.Password /></Form.Item><Form.Item label="新密码" name="new_password" rules={[{required:true},{min:8,message:'至少 8 位'}]}><Input.Password /></Form.Item><Form.Item label="确认新密码" name="confirm" rules={[{required:true}]}><Input.Password /></Form.Item><Button type="primary" htmlType="submit" block>确认并重新登录</Button></Form></Card></div>;
};
export default ForcePasswordChange;
