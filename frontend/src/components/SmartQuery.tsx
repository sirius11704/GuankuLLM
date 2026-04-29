import React, { useState, useEffect } from 'react';
import { Card, Tabs, Form, Input, Button, List, Select, Typography, Space, message, Collapse, Spin, Modal, DatePicker } from 'antd';
import { SearchOutlined, BulbOutlined, ReadOutlined, BarChartOutlined, SaveOutlined, MessageOutlined, SendOutlined } from '@ant-design/icons';
import MermaidChart from './MermaidChart';
import axios from 'axios';
import dayjs from 'dayjs';
import ReactMarkdown from 'react-markdown';

const { Title, Paragraph, Text } = Typography;
const { Option } = Select;
const { TextArea } = Input;
const { Panel } = Collapse;

import client from '../api/client';

interface Project {
  id: number;
  name: string;
}

const SmartQuery: React.FC = () => {
  const [loading, setLoading] = useState(false);
  const [analysisResult, setAnalysisResult] = useState<any>(null);
  const [policyResult, setPolicyResult] = useState<any>(null);
  const [dataResult, setDataResult] = useState<any>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  
  // Chat State
  const [chatHistory, setChatHistory] = useState<{role: string, content: string}[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatLoading, setChatLoading] = useState(false);

  // Forms
  const [analysisForm] = Form.useForm();
  const [policyForm] = Form.useForm();
  const [dataForm] = Form.useForm();
  
  // Log Saving
  const [currentProjectId, setCurrentProjectId] = useState<number | null>(null);

  useEffect(() => {
    fetchProjects();
  }, []);

  const fetchProjects = async () => {
    try {
      const res = await client.get('/projects/');
      setProjects(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  const handleAnalysis = async (values: any) => {
    setLoading(true);
    try {
      const res = await client.post('/knowledge/analyze-requirements', { scenario: values.query });
      setAnalysisResult(res.data);
      message.success("分析完成");
    } catch (err) {
      message.error("分析失败");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handlePolicy = async (values: any) => {
    setLoading(true);
    try {
      const res = await client.post('/knowledge/query-policy', { 
        location: values.location,
        industry: values.industry,
        query: values.query
      });
      setPolicyResult(res.data);
      message.success("查询完成");
    } catch (err) {
      message.error("查询失败");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleDataQuery = async (values: any) => {
    setLoading(true);
    setCurrentProjectId(values.project_id);
    try {
      const res = await client.post('/knowledge/query-data', {
        project_id: values.project_id,
        query: values.query
      });
      setDataResult(res.data);
      message.success("查询完成");
    } catch (err) {
      message.error("查询失败");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleChatSend = async () => {
      if (!chatInput.trim()) return;
      
      const newMsg = { role: 'user', content: chatInput };
      const updatedHistory = [...chatHistory, newMsg];
      setChatHistory(updatedHistory);
      setChatInput("");
      setChatLoading(true);
      
      try {
          // Streaming implementation
          // Fetch API allows reading stream
          const response = await fetch(`${client.defaults.baseURL}/chat/general`, {
              method: 'POST',
              headers: {
                  'Content-Type': 'application/json',
                  // Add auth header if needed (client usually handles it, but fetch needs manual)
                  // Assuming client.defaults.headers.common['Authorization'] is set?
                  // We might need to get token from localStorage if client intercepts.
                  'Authorization': `Bearer ${localStorage.getItem('token')}` 
              },
              body: JSON.stringify({
                  query: newMsg.content,
                  history: chatHistory // Send previous history
              })
          });
          
          if (!response.body) throw new Error("No response body");
          
          const reader = response.body.getReader();
          const decoder = new TextDecoder();
          let aiMsg = { role: 'assistant', content: '' };
          
          // Add empty assistant message to display immediately
          setChatHistory([...updatedHistory, aiMsg]);
          
          while (true) {
              const { done, value } = await reader.read();
              if (done) break;
              
              const chunk = decoder.decode(value, { stream: true });
              aiMsg.content += chunk;
              
              // Update state with new chunk
              setChatHistory(prev => {
                  const newH = [...prev];
                  newH[newH.length - 1] = { ...aiMsg };
                  return newH;
              });
          }
          
      } catch (err) {
          message.error("发送失败");
          console.error(err);
      } finally {
          setChatLoading(false);
      }
  };

  const renderChat = () => (
      <div style={{ display: 'flex', flexDirection: 'column', height: '70vh', background: '#fff', borderRadius: 12, boxShadow: '0 2px 8px rgba(0,0,0,0.05)' }}>
          <div style={{ flex: 1, overflowY: 'auto', padding: '24px 24px', scrollBehavior: 'smooth' }}>
              {chatHistory.length === 0 && (
                  <div style={{ textAlign: 'center', marginTop: '10vh', color: '#888' }}>
                      <div style={{ 
                          width: 80, height: 80, borderRadius: '50%', background: '#e6f7ff', 
                          display: 'flex', alignItems: 'center', justifyContent: 'center', margin: '0 auto 24px' 
                      }}>
                          <BulbOutlined style={{ fontSize: 40, color: '#1890ff' }} />
                      </div>
                      <Title level={3} style={{ color: '#333' }}>我是您的首席工程咨询智库</Title>
                      <Paragraph style={{ fontSize: 16, color: '#666', maxWidth: 600, margin: '0 auto' }}>
                          您可以询问项目流程、政策法规、技术标准等问题。
                      </Paragraph>
                  </div>
              )}
              {chatHistory.map((msg, idx) => (
                  <div key={idx} style={{ 
                      marginBottom: 24, 
                      display: 'flex', 
                      justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start',
                      alignItems: 'flex-start'
                  }}>
                      {msg.role !== 'user' && (
                          <div style={{ 
                              width: 32, height: 32, borderRadius: '50%', background: '#1890ff', 
                              color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center',
                              marginRight: 12, flexShrink: 0, marginTop: 4
                          }}>
                              <BulbOutlined />
                          </div>
                      )}
                      
                      <div style={{ 
                          padding: '12px 20px', 
                          borderRadius: msg.role === 'user' ? '20px 20px 4px 20px' : '4px 20px 20px 20px', 
                          background: msg.role === 'user' ? '#1890ff' : '#f5f5f5',
                          color: msg.role === 'user' ? '#fff' : '#333',
                          maxWidth: '75%',
                          boxShadow: msg.role === 'user' ? '0 4px 12px rgba(24, 144, 255, 0.2)' : 'none',
                          fontSize: 15,
                          lineHeight: 1.6
                      }}>
                          {msg.role === 'user' ? (
                              msg.content
                          ) : (
                              <div className="markdown-body" style={{ color: '#333' }}>
                                  <ReactMarkdown components={{
                                      code({node, inline, className, children, ...props}: any) {
                                          return !inline ? (
                                              <div style={{ background: '#e6e6e6', padding: '8px 12px', borderRadius: 4, margin: '8px 0', overflowX: 'auto' }}>
                                                  <code className={className} {...props}>{children}</code>
                                              </div>
                                          ) : (
                                              <code style={{ background: 'rgba(0,0,0,0.05)', padding: '2px 4px', borderRadius: 3 }} {...props}>{children}</code>
                                          )
                                      }
                                  }}>
                                      {msg.content}
                                  </ReactMarkdown>
                              </div>
                          )}
                      </div>
                  </div>
              ))}
              {chatLoading && (
                  <div style={{ display: 'flex', alignItems: 'center', marginLeft: 44 }}>
                      <Spin size="small" /> <span style={{ marginLeft: 8, color: '#999' }}>思考中...</span>
                  </div>
              )}
          </div>
          
          <div style={{ padding: '20px 24px', borderTop: '1px solid #f0f0f0', background: '#fff', borderRadius: '0 0 12px 12px' }}>
              <div style={{ 
                  position: 'relative', 
                  border: '1px solid #d9d9d9', 
                  borderRadius: 12, 
                  padding: '8px 12px',
                  boxShadow: '0 2px 6px rgba(0,0,0,0.05)',
                  background: '#fff',
                  transition: 'all 0.3s'
              }}>
                  <TextArea 
                      value={chatInput}
                      onChange={e => setChatInput(e.target.value)}
                      onPressEnter={(e) => {
                          if (!e.shiftKey) {
                              e.preventDefault();
                              handleChatSend();
                          }
                      }}
                      placeholder="请输入咨询问题... (Shift+Enter 换行)"
                      autoSize={{ minRows: 1, maxRows: 6 }}
                      bordered={false}
                      style={{ paddingRight: 40, resize: 'none' }}
                  />
                  <Button 
                      type="primary" 
                      shape="circle" 
                      icon={<SendOutlined />} 
                      onClick={handleChatSend} 
                      loading={chatLoading} 
                      disabled={!chatInput.trim()}
                      style={{ 
                          position: 'absolute', 
                          right: 8, 
                          bottom: 8,
                          boxShadow: 'none'
                      }} 
                  />
              </div>
              <div style={{ textAlign: 'center', marginTop: 8, color: '#bfbfbf', fontSize: 12 }}>
                  AI生成内容仅供参考，请以官方文件为准。
              </div>
          </div>
      </div>
  );

  const renderAnalysis = () => (
    <Card styles={{ body: { padding: 24 } }} variant="borderless">
      <Form form={analysisForm} layout="vertical" onFinish={handleAnalysis}>
        <Form.Item name="query" label="场景描述" rules={[{ required: true }]}>
          <TextArea rows={6} placeholder="请输入项目背景和场景描述，AI将为您分析需求..." />
        </Form.Item>
        <Button type="primary" htmlType="submit" icon={<SearchOutlined />} loading={loading}>
          开始分析
        </Button>
      </Form>

      {analysisResult && (
        <div style={{ marginTop: 24 }}>
          <Title level={5}><BulbOutlined /> 需求分析报告</Title>
          <Paragraph>{analysisResult.analysis}</Paragraph>
          
          <Title level={5}>需完成的工作 (WBS)</Title>
          <List
            size="small"
            bordered
            dataSource={analysisResult.tasks}
            renderItem={(item: any) => <List.Item>{item}</List.Item>}
          />
          
          {analysisResult.flowchart_mermaid && (
            <div style={{ marginTop: 16 }}>
               <Title level={5}>建议工作流程</Title>
               <MermaidChart chart={analysisResult.flowchart_mermaid} />
            </div>
          )}
        </div>
      )}
    </Card>
  );

  const renderPolicy = () => (
    <Card styles={{ body: { padding: 24 } }} variant="borderless">
      <Form form={policyForm} layout="vertical" onFinish={handlePolicy}>
        <Space style={{ display: 'flex', marginBottom: 16 }}>
             <Form.Item name="location" label="项目地点" rules={[{ required: true }]} style={{ width: 200, marginBottom: 0 }}>
               <Input placeholder="例如：北京" />
             </Form.Item>
             <Form.Item name="industry" label="行业类型" rules={[{ required: true }]} style={{ width: 200, marginBottom: 0 }}>
               <Select placeholder="选择行业">
                 <Option value="建筑">建筑工程</Option>
                 <Option value="市政">市政工程</Option>
                 <Option value="机电">机电工程</Option>
                 <Option value="IT">IT/软件</Option>
               </Select>
             </Form.Item>
        </Space>
        <Form.Item name="query" label="政策查询需求" rules={[{ required: true }]}>
          <TextArea rows={4} placeholder="请输入您想查询的政策内容..." />
        </Form.Item>
        <Button type="primary" htmlType="submit" icon={<ReadOutlined />} loading={loading}>
          查询政策
        </Button>
      </Form>

      {policyResult && (
        <div style={{ marginTop: 24 }}>
          <Title level={5}>查询结果</Title>
          <Paragraph>{policyResult.answer}</Paragraph>
          
          <Title level={5}>相关政策文件</Title>
          <Collapse>
            {policyResult.policies?.map((p: any, idx: number) => (
              <Panel header={p.title} key={idx}>
                <p><b>摘要：</b>{p.summary}</p>
                <p><b>原文节选：</b></p>
                <div style={{ background: '#f5f5f5', padding: 8, borderRadius: 4 }}>
                  {p.content_excerpt}
                </div>
              </Panel>
            ))}
          </Collapse>
        </div>
      )}
    </Card>
  );

  const renderDataQuery = () => (
    <Card styles={{ body: { padding: 24 } }} variant="borderless">
      <Form form={dataForm} layout="vertical" onFinish={handleDataQuery}>
         <Form.Item name="project_id" label="选择项目" rules={[{ required: true }]}>
           <Select placeholder="请选择要查询的项目" showSearch optionFilterProp="children">
             {projects.map(p => (
               <Option key={p.id} value={p.id}>{p.name}</Option>
             ))}
           </Select>
         </Form.Item>
        <Form.Item name="query" label="查询内容" rules={[{ required: true }]}>
          <TextArea rows={4} placeholder="请输入您想查询的项目数据..." />
        </Form.Item>
        <Button type="primary" htmlType="submit" icon={<BarChartOutlined />} loading={loading}>
          查询数据
        </Button>
      </Form>

      {dataResult && (
        <div style={{ marginTop: 24 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
             <Title level={5} style={{ margin: 0 }}>查询结果</Title>
          </div>
          <Card style={{ background: '#f6ffed', borderColor: '#b7eb8f' }}>
             <div style={{ whiteSpace: 'pre-wrap' }}>{dataResult.answer}</div>
          </Card>
        </div>
      )}
    </Card>
  );

  return (
    <div style={{ padding: 24 }}>
      <Title level={2}><SearchOutlined /> 智能查询中心</Title>
      <Paragraph>这里集成了基于RAG技术的知识库问答、政策查询与项目数据分析功能。</Paragraph>
      
      <Tabs
        defaultActiveKey="general"
        items={[
          {
            key: 'general',
            label: <span><MessageOutlined />常规查询</span>,
            children: renderChat()
          },
          {
            key: 'analysis',
            label: <span><BulbOutlined />需求分析</span>,
            children: renderAnalysis()
          },
          {
            key: 'policy',
            label: <span><ReadOutlined />政策查询</span>,
            children: renderPolicy()
          },
          {
            key: 'data',
            label: <span><BarChartOutlined />数据查询</span>,
            children: renderDataQuery()
          },
        ]}
      />
    </div>
  );
};

export default SmartQuery;
