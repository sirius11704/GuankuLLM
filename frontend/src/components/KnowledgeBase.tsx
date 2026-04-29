import React, { useState, useEffect } from 'react';
import { Upload, Button, Table, Tag, Input, message, Modal, Descriptions, Space, Select, Popconfirm, Progress, Spin, Grid, List, Card, Typography } from 'antd';
import { InboxOutlined, SearchOutlined, DeleteOutlined, DownloadOutlined, ZoomInOutlined, ZoomOutOutlined, EditOutlined, ReloadOutlined } from '@ant-design/icons';
import type { UploadProps } from 'antd';
import axios from 'axios';

const { Dragger } = Upload;
const { Option } = Select;
const { useBreakpoint } = Grid;
const { Title, Text } = Typography;

import client from '../api/client';
import { useUser, UserRole } from '../context/UserContext';

interface KnowledgeItem {
  id: number;
  title: string;
  category: string;
  content_summary: string;
  file_path: string;
  upload_date: string;
  tags: string | null;
  parsed_content?: string;
  meta_info?: string;
  project_id?: number | null;
}

interface Project {
    id: number;
    name: string;
}

const KnowledgeBase: React.FC = () => {
  const { currentUserRole } = useUser();
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const isGuest = currentUserRole === UserRole.GUEST;
  const isMobileReadOnly = isMobile || isGuest;
  const [fileList, setFileList] = useState<KnowledgeItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0); 
  const [selectedItem, setSelectedItem] = useState<KnowledgeItem | null>(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState(false);
  const [isPreviewModalOpen, setIsPreviewModalOpen] = useState(false);
  const [parseJobId, setParseJobId] = useState<string | null>(null);
  const [parseJobStatus, setParseJobStatus] = useState<any>(null);
  const [isParseJobModalOpen, setIsParseJobModalOpen] = useState(false);
  
  // Manual Entry States
  const [isManualModalOpen, setIsManualModalOpen] = useState(false);
  const [manualStep, setManualStep] = useState(0); // 0: Input, 1: Check, 2: Merge/Confirm
  const [manualTaskNode, setManualTaskNode] = useState("");
  const [manualContent, setManualContent] = useState("");
  const [manualTitle, setManualTitle] = useState("");
  const [similarItems, setSimilarItems] = useState<any[]>([]);
  const [mergeTargetId, setMergeTargetId] = useState<number | null>(null);
  const [mergedContent, setMergedContent] = useState("");
  
  const [searchText, setSearchText] = useState("");
  const [filterProject, setFilterProject] = useState<number | undefined>(undefined); 
  const [projectList, setProjectList] = useState<Project[]>([]);
  
  // New Upload Project Association State
  const [uploadProjectId, setUploadProjectId] = useState<number | undefined>(undefined);
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [currentFile, setCurrentFile] = useState<File | null>(null);

  // Edit Category State
  const [isEditingCategory, setIsEditingCategory] = useState(false);
  const [newCategory, setNewCategory] = useState("");

  const handleUpdateCategory = async () => {
      if (!selectedItem || !newCategory) return;
      try {
          await client.patch(`/knowledge/${selectedItem.id}`, { category: newCategory });
          message.success("分类修改成功");
          setIsEditingCategory(false);
          setSelectedItem({ ...selectedItem, category: newCategory });
          
          // Manually update file list to reflect change immediately
          setFileList(prev => prev.map(item => 
              item.id === selectedItem.id ? { ...item, category: newCategory } : item
          ));
          
          fetchFiles();
      } catch (e) {
          message.error("修改失败");
      }
  };

  useEffect(() => {
    fetchFiles();
    if (!isGuest) {
      fetchProjects();
    }
  }, [filterProject, searchText, isGuest]);

  const fetchProjects = async () => {
    try {
      const res = await client.get<Project[]>('/projects/');
      setProjectList(res.data);
    } catch (err) {
      console.error("Failed to fetch projects");
    }
  };




  const fetchFiles = async () => {
    setLoading(true);
    try {
      const params: any = {
          sort_by: 'date'
      };
      if (searchText) params.query = searchText;
      if (!isGuest && filterProject !== undefined) params.project_id = filterProject;
      
      const res = await client.get('/knowledge/', { params });
      
      // Also fetch saved work logs if no search/filter or if filterProject is set
      // Assuming logs are returned from a different endpoint or we should include them here.
      // The user wants "Project Management Assistant - Log Library" to show logs.
      // If this component IS the Log Library, we should probably fetch logs too.
      // Let's assume we want to show logs as "files" or entries here?
      // Or maybe the user means a specific "Log Library" tab/page?
      // Given the instruction "Module name is Log Library" (日志库), 
      // let's try to fetch logs and append them if they are "Saved".
      
      let logs = [];
      if (filterProject) {
           const logRes = await client.get(`/projects/${filterProject}/work-logs`);
           logs = logRes.data.filter((l: any) => l.status === 'Saved').map((l: any) => ({
               id: `log-${l.id}`, // String ID to avoid collision? Or negative?
               title: `日志: ${l.user_name} - ${l.log_date}`,
               category: '工作日志',
               content_summary: l.content,
               file_path: '',
               upload_date: l.log_date,
               tags: `评分:${l.score}`,
               project_id: l.project_id,
               // Custom fields for display
               is_log: true,
               hours: l.hours
           }));
      }
      
      // Merge logs into fileList?
      // The Interface KnowledgeItem has numeric ID. 
      // We might need to adjust or keep them separate.
      // For now, let's just append and handle IDs carefully.
      
      // Actually, let's just use the files for now. 
      // If the user means "KnowledgeBase" is the "Log Library", 
      // then we should probably add a tab for Logs or mix them.
      // But based on "only saved logs show... logic incorrect", 
      // it implies they want ALL logs or a specific view.
      // Let's modify the requirement: "Show all logs in Log Library, not just saved ones".
      // If we are indeed in the Log Library component.
      
      // Wait, the user said "This module name is Log Library". 
      // If KnowledgeBase.tsx IS that module, then I should show all logs.
      
      if (filterProject) {
           const logRes = await client.get(`/projects/${filterProject}/work-logs`);
           // Show ALL logs, not just saved.
           logs = logRes.data.map((l: any) => ({
               id: -l.id, // Negative ID for logs
               title: `日志: ${l.user_name} - ${l.log_date} (${l.status === 'Saved' ? '已归档' : l.status === 'Returned' ? '已退回' : '已提交'})`,
               category: '工作日志',
               content_summary: l.content,
               file_path: '',
               upload_date: l.log_date,
               tags: `评分:${l.score} 工时:${l.hours}h`,
               project_id: l.project_id,
               is_log: true
           }));
           
           setFileList([...res.data, ...logs]);
      } else {
          setFileList(res.data);
      }

    } catch (err: any) {
      let errMsg = "获取文件列表失败";
      if (err.message) errMsg += `: ${err.message}`;
      message.error(errMsg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!isGuest) {
      fetchProjects();
    }
    fetchFiles();
  }, [searchText, filterProject, isGuest]);
  
  const handleDelete = async (id: number) => {
      try {
          await client.delete(`/knowledge/${id}`);
          message.success("删除成功");
          fetchFiles();
      } catch (e) {
          message.error("删除失败");
      }
  };

  const updateProjectLink = async (itemId: number, projectId: number | null) => {
      try {
          await client.patch(`/knowledge/${itemId}`, { project_id: projectId });
          message.success(projectId ? "已关联项目" : "已存入通用数据库");
          fetchFiles();
      } catch (e) {
          message.error("更新失败");
      }
  };

  // --- Manual Entry Logic ---
  
  const openManualEntry = () => {
      setManualStep(0);
      setManualTaskNode("");
      setManualContent("");
      setManualTitle("");
      setSimilarItems([]);
      setMergeTargetId(null);
      setMergedContent("");
      setIsManualModalOpen(true);
  };

  const handleCheckSimilarity = async () => {
      if (!manualTaskNode || !manualContent || !manualTitle) {
          message.warning("请填写完整信息");
          return;
      }
      setLoading(true);
      try {
          const res = await client.post('/knowledge/check-similarity', {
              task_node: manualTaskNode,
              content: manualContent
          });
          if (res.data.has_similar) {
              setSimilarItems(res.data.items);
              setManualStep(1);
          } else {
              // No similar items, create directly
              await handleCreateManual();
          }
      } catch (err) {
          message.error("查重失败");
      } finally {
          setLoading(false);
      }
  };

  const handleMerge = async (originalId: number) => {
      setMergeTargetId(originalId);
      setLoading(true);
      try {
          const res = await client.post('/knowledge/merge', {
              original_id: originalId,
              new_content: manualContent
          });
          setMergedContent(res.data.merged_content);
          setManualStep(2);
      } catch (err) {
          message.error("合并分析失败");
      } finally {
          setLoading(false);
      }
  };

  const handleConfirmMerge = async () => {
      if (!mergeTargetId) return;
      setLoading(true);
      try {
          // Update the original item with merged content
          await client.post(`/knowledge/update-content/${mergeTargetId}`, { content: mergedContent });
          message.success("合并并更新成功！");
          setIsManualModalOpen(false);
          fetchFiles();
      } catch (err) {
          message.error("保存失败");
      } finally {
          setLoading(false);
      }
  };

  const handleCreateManual = async () => {
      setLoading(true);
      try {
          await client.post('/knowledge/create-manual', {
              title: manualTitle,
              task_node: manualTaskNode,
              content: manualContent,
              project_id: filterProject === -1 ? null : filterProject
          });
          message.success("知识录入成功！");
          setIsManualModalOpen(false);
          fetchFiles();
      } catch (err) {
          message.error("录入失败");
      } finally {
          setLoading(false);
      }
  };

  const [previewContent, setPreviewContent] = useState<{type: string, content?: string, url?: string, message?: string} | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  const [previewScale, setPreviewScale] = useState(1);
  const handlePreview = async (item: KnowledgeItem) => {
    setSelectedItem(item);
    setIsPreviewModalOpen(true);
    setPreviewLoading(true);
    setPreviewContent(null);
    setPreviewScale(1);
    
    try {
        // Need to pass token in query if it's PDF to support iframe auth
        const token = localStorage.getItem('token');
        const res = await client.get(`/knowledge/preview/${item.id}`);
        // If it's PDF, append token to the URL provided by backend
        if (res.data.type === 'pdf' && token) {
            // Check if URL already has query params
            const separator = res.data.url.includes('?') ? '&' : '?';
            res.data.url += `${separator}token=${encodeURIComponent(token)}`;
        }
        setPreviewContent(res.data);
    } catch (err: any) {
        console.error("Preview error:", err);
        const msg = err.response?.data?.detail || err.message || '无法获取预览内容';
        setPreviewContent({ type: 'error', message: `预览请求失败: ${msg}` });
    } finally {
        setPreviewLoading(false);
    }
  };

  const handleZoomIn = () => setPreviewScale(prev => Math.min(prev + 0.2, 3));
  const handleZoomOut = () => setPreviewScale(prev => Math.max(prev - 0.2, 0.5));

  const handleDownload = async (item: KnowledgeItem) => {
      try {
          message.loading({ content: '正在准备下载...', key: 'download' });
          const token = localStorage.getItem('token');
          const response = await client.get(`/knowledge/file/${item.id}`, {
              responseType: 'blob',
              params: { token }
          });
          
          // Check if blob is actually JSON/HTML error
          if (response.headers['content-type'] && (
              response.headers['content-type'].includes('application/json') || 
              response.headers['content-type'].includes('text/html')
          )) {
              // Try to read the blob as text to see the error
              const text = await response.data.text();
              console.error("Download error response:", text);
              message.error({ content: "下载失败: 文件不存在或服务器错误", key: 'download' });
              return;
          }
          
          const url = window.URL.createObjectURL(new Blob([response.data]));
          const link = document.createElement('a');
          link.href = url;
          
          // Use item.title but ensure extension matches content type if possible, 
          // or rely on Content-Disposition filename if we could parse it (complex in JS).
          // For now, use item.title + extension from file_path if available in item (it is not).
          // We can try to guess extension from title or just leave it.
          // Better: The browser usually respects the Content-Disposition filename from the blob response 
          // if we just navigate to it, but for programmatic download with <a>, we set 'download' attr.
          // If we don't set 'download', it might display.
          // Let's set 'download' to item.title.
          
          // Try to get extension from content-type
          let filename = item.title || 'download';
          // If title doesn't have extension, maybe append one? 
          // Actually, let's rely on the user having uploaded with extension.
          
          link.setAttribute('download', filename);
          document.body.appendChild(link);
          link.click();
          link.remove();
          window.URL.revokeObjectURL(url);
          message.success({ content: '下载开始', key: 'download' });
      } catch (err) {
          console.error("Download error:", err);
          message.error({ content: "下载请求失败", key: 'download' });
      }
  };

  const confirmUpload = async () => {
      // Logic moved to direct upload flow
  };

  const uploadProps: UploadProps = {
    name: 'file',
    multiple: false,
    showUploadList: false,
    customRequest: async (options) => {
        const { file } = options;
        const currentFile = file as File;

        // Check permission
        if (currentUserRole !== UserRole.ADMIN && currentUserRole !== UserRole.PROJECT_MANAGER) {
            message.error("您没有权限上传文件");
            return;
        }
        
        message.loading({ content: '正在上传并智能分析...', key: 'uploadKey', duration: 0 });
        setUploading(true); 
        setUploadProgress(0);

        const fmData = new FormData();
        fmData.append("file", currentFile);
        // Do NOT append project_id initially, let system analyze

        try {
            const res = await client.post('/knowledge/upload', fmData, {
                headers: { 'Content-Type': 'multipart/form-data' },
                onUploadProgress: (progressEvent) => {
                    const percent = progressEvent.total ? Math.round((progressEvent.loaded * 100) / progressEvent.total) : 0;
                    setUploadProgress(percent);
                }
            });

            message.success({ content: '上传分析完成！', key: 'uploadKey', duration: 3 });
            setUploading(false);
            fetchFiles(); 
            
            const item = res.data as KnowledgeItem;
            
            // Logic: System analyzed project -> Ask confirmation
            // If project detected:
            if (item.project_id) {
                 const project = projectList.find(p => p.id === item.project_id);
                 const projectName = project ? project.name : "未知项目";
                 
                 Modal.confirm({
                     title: 'AI智能归类确认',
                     content: `系统分析该文件属于项目：【${projectName}】。是否确认关联？`,
                     okText: '确认关联',
                     cancelText: '不关联（存入通用库）',
                     onOk: () => {
                         message.success("已确认关联");
                     },
                     onCancel: async () => {
                         // Unlink -> General Library
                         await updateProjectLink(item.id, null);
                     }
                 });
            } else {
                 // No project detected -> Ask if user wants to link manually or keep general
                 Modal.confirm({
                     title: '未识别到关联项目',
                     content: '系统未分析出明确的项目归属。是否手动关联项目？',
                     okText: '手动关联',
                     cancelText: '存入通用库',
                     onOk: async () => {
                         // Trigger manual selection modal (reuse existing updateProjectLink logic or show a modal)
                         // Simple approach: show a list of projects to select
                         // For now, let's just tell them they can edit it in the list
                         message.info("请在列表中点击'操作'栏进行修改关联");
                     },
                     onCancel: () => {
                         message.info("已存入通用知识库");
                     }
                 });
            }

        } catch (err: any) {
            message.error({ content: `上传失败: ${err.message}`, key: 'uploadKey' });
            setUploading(false);
        }
    }
  };

  const handleViewDetail = (item: KnowledgeItem) => {
    setSelectedItem(item);
    setIsDetailModalOpen(true);
  };

  const safeParseMetaInfo = (value?: string) => {
    if (!value) return {};
    const s = value.trim();
    if (!s) return {};
    if (s.startsWith('sha1:')) {
      return { sha1: s.slice(5) };
    }
    try {
      return JSON.parse(s);
    } catch {
      return { raw: s };
    }
  };

  const pollParseJob = async (jobId: string) => {
    try {
      const res = await client.get(`/knowledge/parse-jobs/${jobId}`);
      setParseJobStatus(res.data);
      if (res.data?.status === 'done' || res.data?.status === 'error') {
        return;
      }
    } catch (e) {
    }
    window.setTimeout(() => pollParseJob(jobId), 1200);
  };

  const startParseJob = async () => {
    try {
      const res = await client.post('/knowledge/parse-jobs/submit', {
        mode: 'uploads_only',
        limit: 2000,
        fix_titles: true,
        fix_meta: true,
        uploads_prefix: '/root/uploads'
      });
      const jobId = res.data?.job_id as string | undefined;
      if (!jobId) {
        message.error('任务受理失败：未返回 Job ID');
        return;
      }
      setParseJobId(jobId);
      setParseJobStatus({ job_id: jobId, status: 'queued' });
      setIsParseJobModalOpen(true);
      pollParseJob(jobId);
      message.success('知识库后台解析任务已受理');
    } catch (e: any) {
      message.error(e?.response?.data?.detail || '无法启动后台解析任务');
    }
  };

  return (
    <div style={{ padding: isMobile ? 12 : 24 }}>
      {!isMobileReadOnly && (
        <div style={{ marginBottom: 24 }}>
            {uploading && (
                <div style={{ marginBottom: 16, padding: 16, background: '#f5f5f5', borderRadius: 8, textAlign: 'center' }}>
                    <Progress type="circle" percent={uploadProgress} width={60} />
                    <div style={{ marginTop: 10 }}>
                      <div style={{ fontWeight: 'bold' }}>
                          {uploadProgress < 100 ? '正在上传文件...' : '正在进行AI智能分析与归类，请稍候...'}
                      </div>
                    </div>
                    <div style={{ marginTop: 10, color: '#888', fontSize: 12 }}>请勿关闭窗口</div>
                </div>
            )}
            <Dragger {...uploadProps} disabled={uploading} style={{ border: 'none', background: 'transparent' }}>
              <p className="ant-upload-drag-icon">
                <InboxOutlined />
              </p>
              <p className="ant-upload-text">点击或拖拽文件到此区域上传</p>
              <p className="ant-upload-hint">
                支持 Word, PDF, Excel, TXT 等格式。系统将自动提取文本、分析内容、归类并关联项目。
              </p>
            </Dragger>
        </div>
      )}
      
      <div style={{ marginTop: 24 }}>
        <div style={{ display: 'flex', flexDirection: isMobile ? 'column' : 'row', justifyContent: 'space-between', marginBottom: 16, alignItems: isMobile ? 'stretch' : 'center', gap: 12 }}>
            <div style={{ display: 'flex', flexDirection: isMobile ? 'column' : 'row', gap: 12, alignItems: isMobile ? 'stretch' : 'center', width: isMobile ? '100%' : 'auto' }}>
                <Title level={isMobile ? 5 : 4} style={{ margin: 0 }}>知识库文件列表</Title>
                {!isMobileReadOnly && <Button type="primary" icon={<InboxOutlined />} onClick={openManualEntry}>录入知识</Button>}
                {!isMobileReadOnly && currentUserRole === UserRole.ADMIN && (
                  <Button icon={<ReloadOutlined />} onClick={startParseJob}>后台解析/修复</Button>
                )}
                <Input.Search 
                    placeholder="搜索文件名称..." 
                    onSearch={setSearchText} 
                    style={{ width: isMobile ? '100%' : 250 }} 
                    allowClear 
                />
                <Select 
                    placeholder="筛选来源" 
                    style={{ width: isMobile ? '100%' : 200 }} 
                    allowClear 
                    onChange={(val) => setFilterProject(val)}
                >
                    <Option value={-1}>通用知识库 (无项目)</Option>
                    {projectList.map(p => (
                        <Option key={p.id} value={p.id}>{p.name}</Option>
                    ))}
                </Select>
            </div>
            <Button icon={<SearchOutlined />} onClick={fetchFiles} block={isMobile}>刷新</Button>
        </div>

        {isMobile ? (
          <List
            loading={loading}
            dataSource={fileList}
            pagination={{ pageSize: 10 }}
            renderItem={(record) => {
              const project = projectList.find(p => p.id === record.project_id);
              let color = 'default';
              if (record.category === '项目文件' || record.category === 'Project Data') color = 'blue';
              else if (record.category === '政策文件' || record.category === 'Policy') color = 'red';
              else if (record.category === '专家经验' || record.category === 'Experience') color = 'purple';
              else if (record.category === '管理制度' || record.category === 'Template') color = 'orange';
              else if (record.category === '通用文件') color = 'green';
              return (
                <List.Item style={{ padding: 0, marginBottom: 12 }}>
                  <Card style={{ width: '100%' }} bodyStyle={{ padding: 14 }}>
                    <Space direction="vertical" size={10} style={{ width: '100%' }}>
                      <div>
                        <div style={{ fontWeight: 600, fontSize: 15, color: '#1890ff', lineHeight: 1.5 }} onClick={() => handleViewDetail(record)}>
                          {record.title}
                        </div>
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          {record.content_summary || '暂无摘要'}
                        </Text>
                      </div>
                      <Space wrap>
                        <Tag color={color}>{record.category}</Tag>
                        <Tag>{project ? project.name : '通用库'}</Tag>
                      </Space>
                      <Space wrap>
                        <Button size="small" onClick={() => handleViewDetail(record)}>概览</Button>
                        <Button type="primary" size="small" onClick={() => handlePreview(record)}>在线阅读</Button>
                      </Space>
                    </Space>
                  </Card>
                </List.Item>
              );
            }}
          />
        ) : (
          <Table 
            dataSource={fileList}
            rowKey="id"
            loading={loading}
            pagination={{ pageSize: 10 }}
            columns={[
              { title: '文档信息', dataIndex: 'title', width: '40%', render: (text, record) => (
                  <div>
                      <div style={{fontWeight: 600, fontSize: 15, cursor: 'pointer', color: '#1890ff'}} onClick={() => handleViewDetail(record)}>
                          {text}
                      </div>
                      <div style={{color: '#888', fontSize: 12, marginTop: 4, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', maxWidth: 400}}>
                          {record.content_summary || "暂无摘要"}
                      </div>
                  </div>
              )},
              { title: '分类', dataIndex: 'category', width: '15%', render: (text) => {
                  let color = 'default';
                  if (text === '项目文件') color = 'blue';
                  else if (text === '政策文件') color = 'red';
                  else if (text === '专家经验') color = 'purple';
                  else if (text === '管理制度') color = 'orange';
                  else if (text === '通用文件') color = 'green';
                  else if (text === 'Project Data') color = 'blue';
                  else if (text === 'Policy') color = 'red';
                  else if (text === 'Experience') color = 'purple';
                  else if (text === 'Template') color = 'orange';
                  
                  return <Tag color={color}>{text}</Tag>
              }},
              { title: '关联项目', dataIndex: 'project_id', width: '25%', render: (id) => {
                  const project = projectList.find(p => p.id === id);
                  return id ? <span style={{fontSize: 13}}>{project ? project.name : id}</span> : <span style={{color: '#ccc', fontSize: 12}}>通用库</span> 
              }},
              { title: '操作', key: 'action', width: '20%', render: (_, record) => (
                  <Space>
                      <Button type="link" size="small" onClick={() => handleViewDetail(record)}>概览</Button>
                      {!isGuest && <Button type="link" size="small" onClick={() => handlePreview(record)}>在线查看</Button>}
                      {(currentUserRole === UserRole.ADMIN) && (
                          <>
                              <Button type="link" size="small" icon={<DownloadOutlined />} onClick={() => handleDownload(record)} />
                              <Popconfirm title="确认删除？" onConfirm={() => handleDelete(record.id)}>
                                  <Button type="link" danger size="small" icon={<DeleteOutlined />} />
                              </Popconfirm>
                          </>
                      )}
                  </Space>
              )}
            ]}
          />
        )}
      </div>

      <Modal 
        title="文档详情与AI分析结果" 
        open={isDetailModalOpen} 
        onCancel={() => { setIsDetailModalOpen(false); setIsEditingCategory(false); }}
        width={isMobile ? '96%' : 800}
        footer={null}
      >
        {selectedItem && (
            <Descriptions bordered column={1}>
                <Descriptions.Item label="标题">{selectedItem.title}</Descriptions.Item>
                <Descriptions.Item label="分类">
                    {isEditingCategory ? (
                        <Space>
                            <Select 
                                value={newCategory} 
                                onChange={setNewCategory}
                                style={{ width: 150 }}
                            >
                                <Option value="管理制度">管理制度</Option>
                                <Option value="政策文件">政策文件</Option>
                                <Option value="专家经验">专家经验</Option>
                                <Option value="项目文件">项目文件</Option>
                                <Option value="通用文件">通用文件</Option>
                            </Select>
                            <Button type="primary" size="small" onClick={handleUpdateCategory}>保存</Button>
                            <Button size="small" onClick={() => setIsEditingCategory(false)}>取消</Button>
                        </Space>
                    ) : (
                        <Space>
                            <Tag color="blue">{selectedItem.category}</Tag>
                            {!isGuest && (currentUserRole === UserRole.ADMIN) && !isMobileReadOnly && (
                                <Button 
                                    type="link" 
                                    icon={<EditOutlined />} 
                                    size="small" 
                                    onClick={() => {
                                        setNewCategory(selectedItem.category);
                                        setIsEditingCategory(true);
                                    }}
                                >
                                    修改
                                </Button>
                            )}
                        </Space>
                    )}
                </Descriptions.Item>
                <Descriptions.Item label="来源">{selectedItem.file_path === 'manual_entry' ? <Tag color="green">人工录入</Tag> : <Tag color="orange">文件上传</Tag>}</Descriptions.Item>
                <Descriptions.Item label="关联项目">
                    {selectedItem.project_id ? (
                        <span>{projectList.find(p => p.id === selectedItem.project_id)?.name || selectedItem.project_id}</span>
                    ) : '未关联（通用知识库）'}
                </Descriptions.Item>
                <Descriptions.Item label="AI摘要">
                    {selectedItem.content_summary}
                </Descriptions.Item>
                <Descriptions.Item label="AI提取标签">
                     {selectedItem.tags ? selectedItem.tags.split(',').map(tag => <Tag key={tag}>{tag}</Tag>) : '-'}
                </Descriptions.Item>
                <Descriptions.Item label="结构化信息">
                    <pre style={{maxHeight: 200, overflow: 'auto'}}>
                        {JSON.stringify(safeParseMetaInfo(selectedItem.meta_info), null, 2)}
                    </pre>
                </Descriptions.Item>
            </Descriptions>
        )}
      </Modal>

      <Modal
        title="知识库后台解析任务"
        open={isParseJobModalOpen}
        onCancel={() => setIsParseJobModalOpen(false)}
        footer={null}
        width={640}
      >
        <div style={{ whiteSpace: 'pre-wrap' }}>
          <div>任务ID：{parseJobId || '-'}</div>
          <div>状态：{parseJobStatus?.status || '-'}</div>
          <div>总数：{parseJobStatus?.total ?? '-'}</div>
          <div>已处理：{parseJobStatus?.processed ?? '-'}</div>
          <div>成功：{parseJobStatus?.success ?? '-'}</div>
          <div>失败：{parseJobStatus?.failed ?? '-'}</div>
          {parseJobStatus?.error && <div style={{ color: '#ff4d4f' }}>错误：{parseJobStatus.error}</div>}
          {parseJobStatus?.result && <div>结果：{parseJobStatus.result}</div>}
          <div style={{ marginTop: 12 }}>
            <Space>
              <Button onClick={fetchFiles}>刷新列表</Button>
              <Button onClick={() => parseJobId && pollParseJob(parseJobId)}>刷新状态</Button>
            </Space>
          </div>
        </div>
      </Modal>

      <Modal
        title={
            <div style={{display: 'flex', flexDirection: isMobile ? 'column' : 'row', justifyContent: 'space-between', alignItems: isMobile ? 'flex-start' : 'center', gap: 8, marginRight: 30}}>
                <span style={{ wordBreak: 'break-all' }}>{selectedItem?.title || "在线预览"}</span>
                <Space>
                    <Button icon={<ZoomOutOutlined />} onClick={handleZoomOut} size="small" />
                    <span style={{fontSize: 12}}>{Math.round(previewScale * 100)}%</span>
                    <Button icon={<ZoomInOutlined />} onClick={handleZoomIn} size="small" />
                </Space>
            </div>
        }
        open={isPreviewModalOpen}
        onCancel={() => setIsPreviewModalOpen(false)}
        width={isMobile ? '96%' : 1000}
        footer={null}
        style={{ top: isMobile ? 8 : 20 }}
        styles={{ body: { height: isMobile ? '78vh' : '85vh', padding: 0, overflow: 'hidden' } }}
      >
        <div style={{ width: '100%', height: '100%', position: 'relative', background: '#f5f5f5' }}>
            <div style={{
                position: 'absolute',
                top: 0, left: 0, right: 0, bottom: 0,
                zIndex: 999,
                pointerEvents: 'none',
                display: 'flex',
                flexWrap: 'wrap',
                justifyContent: 'center',
                alignContent: 'center',
                overflow: 'hidden'
            }}>
                {Array.from({ length: isMobile ? 8 : 15 }).map((_, i) => (
                    <div key={i} style={{
                        transform: 'rotate(-30deg)',
                        color: 'rgba(0,0,0,0.10)',
                        fontSize: isMobile ? '18px' : '26px',
                        fontWeight: 'bold',
                        margin: isMobile ? '36px' : '80px',
                        userSelect: 'none'
                    }}>
                        仅供系统在线预览
                    </div>
                ))}
            </div>

            <div style={{ width: '100%', height: '100%', overflow: 'auto', padding: isMobile ? '8px' : '20px', position: 'relative', zIndex: 1 }}>
                {previewLoading ? (
                    <div style={{ textAlign: 'center', marginTop: 100 }}><Spin tip="正在生成预览..." /></div>
                ) : previewContent ? (
                    <div style={{ 
                        background: 'white', 
                        minHeight: '100%', 
                        padding: isMobile ? '12px' : '40px', 
                        boxShadow: '0 0 15px rgba(0,0,0,0.05)',
                        position: 'relative',
                        transform: `scale(${previewScale})`,
                        transformOrigin: 'top center',
                        transition: 'transform 0.2s'
                    }}>
                        {previewContent.type === 'pdf' && (
                            <iframe 
                                src={`${client.defaults.baseURL?.replace('/api/v1', '')}${previewContent.url}`}
                                width="100%"
                                height={isMobile ? '560px' : '800px'}
                                style={{ border: 'none' }}
                                title="PDF Preview"
                            />
                        )}
                        
                        {previewContent.type === 'html' && (
                            <div style={{ fontSize: isMobile ? 14 : 16, lineHeight: 1.8 }} dangerouslySetInnerHTML={{ __html: previewContent.content || "" }} />
                        )}
                        
                        {previewContent.type === 'text' && (
                            <div style={{whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: isMobile ? 14 : 16, lineHeight: 1.8}}>{previewContent.content}</div>
                        )}
                        
                        {(previewContent.type === 'error' || previewContent.type === 'unsupported') && (
                            <div style={{ textAlign: 'center', marginTop: 100, color: '#999' }}>
                                <div>{previewContent.message || "该文件格式暂不支持在线直接预览。"}</div>
                                {!isMobileReadOnly && (
                                  <Button 
                                      type="primary" 
                                      icon={<DownloadOutlined />} 
                                      style={{marginTop: 20}}
                                      onClick={() => handleDownload(selectedItem!)}
                                  >
                                      下载原文件
                                  </Button>
                                )}
                            </div>
                        )}
                    </div>
                ) : (
                    <div style={{ textAlign: 'center', marginTop: 100, color: '#999' }}>
                        初始化预览失败
                    </div>
                )}
            </div>
        </div>
      </Modal>

      <Modal
        title="上传文件"
        open={isUploadModalOpen}
        onCancel={() => { setIsUploadModalOpen(false); setCurrentFile(null); }}
        onOk={confirmUpload}
        confirmLoading={uploading}
      >
        <p>已选择文件：{currentFile?.name}</p>
        <div style={{ marginTop: 16 }}>
            <span>关联项目（可选）：</span>
            <Select 
                style={{ width: '100%', marginTop: 8 }}
                placeholder="请选择关联项目（默认为通用库）"
                allowClear
                onChange={(val) => setUploadProjectId(val)}
                value={uploadProjectId}
            >
                {projectList.map(p => (
                    <Option key={p.id} value={p.id}>{p.name}</Option>
                ))}
            </Select>
        </div>
      </Modal>

      <Modal
        title="知识录入"
        open={isManualModalOpen}
        onCancel={() => setIsManualModalOpen(false)}
        width={800}
        footer={null}
      >
          {manualStep === 0 && (
              <Space direction="vertical" style={{ width: '100%' }}>
                  <Input placeholder="知识标题" value={manualTitle} onChange={e => setManualTitle(e.target.value)} />
                  <Input placeholder="对应任务节点（如：前期策划、土地平整施工）" value={manualTaskNode} onChange={e => setManualTaskNode(e.target.value)} />
                  <Input.TextArea placeholder="详细知识内容..." rows={10} value={manualContent} onChange={e => setManualContent(e.target.value)} />
                  <div style={{ textAlign: 'right' }}>
                      <Button type="primary" onClick={handleCheckSimilarity} loading={loading}>下一步：查重</Button>
                  </div>
              </Space>
          )}

          {manualStep === 1 && (
              <div>
                  <p>系统检测到库中已存在与 <b>{manualTaskNode}</b> 相关的经验：</p>
                  <Table 
                    dataSource={similarItems} 
                    rowKey="id"
                    pagination={false}
                    columns={[
                        { title: '标题', dataIndex: 'title' },
                        { title: '摘要', dataIndex: 'content_summary' },
                        { title: '操作', key: 'action', render: (_, record) => <Button type="link" onClick={() => handleMerge(record.id)}>合并到此条</Button> }
                    ]}
                  />
                  <div style={{ marginTop: 16, textAlign: 'right' }}>
                      <Space>
                        <Button onClick={() => setManualStep(0)}>返回修改</Button>
                        <Button type="primary" onClick={handleCreateManual} loading={loading}>不合并，作为新知识保存</Button>
                      </Space>
                  </div>
              </div>
          )}

          {manualStep === 2 && (
              <div>
                  <p>AI已为您自动合并内容，请确认或编辑：</p>
                  <Input.TextArea rows={15} value={mergedContent} onChange={e => setMergedContent(e.target.value)} />
                  <div style={{ marginTop: 16, textAlign: 'right' }}>
                      <Space>
                        <Button onClick={() => setManualStep(1)}>返回</Button>
                        <Button type="primary" onClick={handleConfirmMerge} loading={loading}>确认合并并保存</Button>
                      </Space>
                  </div>
              </div>
          )}
      </Modal>
    </div>
  );
};

export default KnowledgeBase;
