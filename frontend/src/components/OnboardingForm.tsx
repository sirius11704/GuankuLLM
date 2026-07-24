import React, { useEffect, useState } from 'react';
import { Alert, Button, Card, Form, Input, Select, Typography, message } from 'antd';
import { useParams } from 'react-router-dom';
import client from '../api/client';

const OnboardingForm: React.FC = () => {
  const { token = '' } = useParams(); const [data,setData]=useState<any>(null); const [loading,setLoading]=useState(true); const [form]=Form.useForm();
  useEffect(()=>{client.get(`/onboarding/public/${token}`).then(r=>{setData(r.data);form.setFieldsValue({full_name:r.data.full_name})}).catch(e=>message.error(e?.response?.data?.detail||'登记链接无效')).finally(()=>setLoading(false))},[token,form]);
  const submit=async(v:any)=>{if(v.password!==v.confirm)return message.error('两次输入的密码不一致');try{await client.post(`/onboarding/public/${token}`,{...v});message.success('信息已提交，请等待管理员审核')}catch(e:any){message.error(e?.response?.data?.detail||'提交失败')}};
  return <div style={{minHeight:'100vh',background:'#f5f7fb',padding:'48px 16px'}}><Card loading={loading} style={{maxWidth:600,margin:'auto'}}><Typography.Title level={2}>员工信息登记</Typography.Title><Typography.Paragraph type="secondary">请填写真实信息。提交后将由管理员核对并开通系统账号。</Typography.Paragraph><Alert type="info" showIcon message="初始密码仅用于创建账号，首次登录系统后必须修改。" style={{marginBottom:20}}/><Form form={form} layout="vertical" onFinish={submit}><Form.Item name="full_name" label="真实姓名" rules={[{required:true}]}><Input /></Form.Item><Form.Item name="department" label="所属部门" rules={[{required:true}]}><Select options={(data?.department_options||[]).map((x:string)=>({value:x,label:x}))}/></Form.Item><Form.Item name="password" label="设置登录密码" rules={[{required:true},{min:8,message:'至少 8 位'}]}><Input.Password /></Form.Item><Form.Item name="confirm" label="确认登录密码" rules={[{required:true}]}><Input.Password /></Form.Item><Form.Item name="project_name" label="当前参与项目（可空）"><Select allowClear showSearch options={(data?.projects||[]).map((p:any)=>({value:p.name,label:p.name}))}/></Form.Item><Form.Item name="position" label="项目岗位（可空）"><Input placeholder="例如：项目经理、结构工程师" /></Form.Item><Button type="primary" htmlType="submit" block>提交，等待管理员审核</Button></Form></Card></div>;
};
export default OnboardingForm;
