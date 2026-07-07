import React, { useState, useEffect, useCallback } from 'react';
import {
  Upload, Button, Table, Tag, Input, message, Modal, Descriptions, Space, Select,
  Popconfirm, Progress, Spin, Grid, List, Card, Typography, Statistic, Row, Col,
  Tooltip,
} from 'antd';
import {
  InboxOutlined, SearchOutlined, DeleteOutlined, DownloadOutlined,
  ZoomInOutlined, ZoomOutOutlined, EditOutlined, ReloadOutlined,
  ThunderboltOutlined, BarChartOutlined, RobotOutlined, ClockCircleOutlined,
  ExperimentOutlined,
} from '@ant-design/icons';
import type { UploadProps } from 'antd';
import axios from 'axios';
import client from '../api/client';

const AGENT_NAMES: Record<string,string> = {knowledge_consultant:'知识顾问',document_writer:'文档助手',project_planner:'项目规划师',report_engine:'长篇报告引擎',cost_analyst:'投资测算师',resource_advisor:'资源规划顾问',log_manager:'日志管理专员',visual_designer:'可视化设计师',file_formatter:'文件格式师',general_consulting:'通用咨询'};
import { useUser, UserRole } from '../context/UserContext';

const { Dragger } = Upload;
const { Option } = Select;
const { useBreakpoint } = Grid;
const { Title, Text } = Typography;

interface KnowledgeItem {
  id: number; title: string; category: string; content_summary: string;
  file_path: string; upload_date: string; tags: string | null;
  parsed_content?: string; meta_info?: string; project_id?: number | null;
}
interface Project { id: number; name: string; }

interface KbStats {
  total: number; category_counts: Record<string,number>;
  tag_raw_counts: Record<string,number>;
  tag_distill: Record<string,{raw_count:number;effective_count:number;threshold:number;ready:boolean;progress:number;missing:number;avg_calls:number}>;
  top_called: {id:number;title:string;category:string;call_count:number;tags:string}[];
  distill_threshold: number;
}

interface DistilledSkill {
  id: number; name: string; description?: string; tag?: string;
  content?: string; status: string; suggested_agent?: string;
  create_new_agent: boolean; admin_notes?: string;
  hermes_recommendation?: string; created_at: string; updated_at: string;
}

const CAT_COLORS: Record<string,string> = { '政策文件':'#ef4444','管理制度':'#7c3aed','专家经验':'#10b981','通用文件':'#3b82f6' };
const TAG_COLORS = ['#3b82f6','#10b981','#f59e0b','#ef4444','#7c3aed','#06b6d4','#ec4899','#6366f1','#14b8a6','#f97316'];

const KnowledgeBase: React.FC = () => {
  const { currentUserRole } = useUser();
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const isGuest = currentUserRole === UserRole.GUEST;
  const isAdmin = currentUserRole === UserRole.ADMIN || currentUserRole === UserRole.PROJECT_MANAGER;

  const [fileList, setFileList] = useState<KnowledgeItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [kbStats, setKbStats] = useState<KbStats | null>(null);
  const [distillingTag, setDistillingTag] = useState<string | null>(null);
  const [distillResult, setDistillResult] = useState<string | null>(null);
  const [isDistillModalOpen, setIsDistillModalOpen] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);
  const [skills, setSkills] = useState<DistilledSkill[]>([]);
  const [showSkills, setShowSkills] = useState(false);
  const [executingId, setExecutingId] = useState<number|null>(null);
  const [execInstruction, setExecInstruction] = useState('');

  const fetchSkills = async () => { try { const r = await client.get('/knowledge/skills'); setSkills(r.data||[]); } catch {} };
  useEffect(() => { fetchSkills(); }, []);

  const [searchText, setSearchText] = useState("");
  const [filterTag, setFilterTag] = useState<string | undefined>(undefined);
  const [selectedItem, setSelectedItem] = useState<KnowledgeItem | null>(null);
  const [isDetailModalOpen, setIsDetailModalOpen] = useState(false);
  const [isPreviewModalOpen, setIsPreviewModalOpen] = useState(false);
  const [isEditingCategory, setIsEditingCategory] = useState(false);
  const [newCategory, setNewCategory] = useState("");
  const [editingCatId, setEditingCatId] = useState<number | null>(null);
  const [editingCatVal, setEditingCatVal] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);

  const fetchStats = useCallback(async () => {
    try { const r = await client.get('/knowledge/stats'); setKbStats(r.data); } catch {}
  }, []);
  const fetchFiles = useCallback(async () => {
    setLoading(true);
    try {
      const params: Record<string,unknown> = { sort_by: 'date' };
      if (searchText) params.query = searchText;
      const res = await client.get('/knowledge/', { params });
      let data = res.data || [];
      if (filterTag) data = data.filter((f: KnowledgeItem) => (f.tags||'').includes(filterTag));
      setFileList(data);
    } catch { message.error('获取文件列表失败'); }
    setLoading(false);
  }, [searchText, filterTag]);

  useEffect(() => { fetchStats(); fetchFiles(); const t = setInterval(fetchStats, 30000); return () => clearInterval(t); }, [fetchStats, fetchFiles]);

  const handleDelete = async (id: number) => { try { await client.delete(`/knowledge/${id}`); message.success('已删除'); fetchFiles(); fetchStats(); } catch { message.error('删除失败'); } };
  const [previewItem, setPreviewItem] = useState<any>(null);
  const handlePreview = async (item: KnowledgeItem) => {
    setSelectedItem(item);
    try {
      const r = await client.get(`/knowledge/preview/${item.id}`);
      const data = r.data;
      if (data?.type === 'pdf') {
        setPreviewItem({ ...item, previewType: 'pdf', previewUrl: data.url });
      } else {
        setPreviewItem({ ...item, previewType: 'text', previewContent: data?.content || item.parsed_content || '暂无内容' });
      }
    } catch {
      setPreviewItem({ ...item, previewType: 'text', previewContent: item.parsed_content || '暂无内容' });
    }
    setIsPreviewModalOpen(true);
  };
  const handleDownload = async (item: KnowledgeItem) => { const token = localStorage.getItem('token')||''; window.open(`/api/v1/knowledge/file/${item.id}?token=${encodeURIComponent(token)}`, '_blank'); };
  const handleViewDetail = (item: KnowledgeItem) => { setSelectedItem(item); setIsDetailModalOpen(true); };
  const handleUpdateCategory = async () => {
    if (!selectedItem || !newCategory) return;
    try { await client.patch(`/knowledge/${selectedItem.id}`, { category: newCategory }); message.success('已更新');
      setIsEditingCategory(false); setSelectedItem({...selectedItem, category: newCategory});
      setFileList(prev => prev.map(i => i.id===selectedItem.id?{...i, category:newCategory}:i)); fetchStats(); } catch { message.error('更新失败'); }
  };

  const handleDistillTag = async (tag: string) => {
    setDistillingTag(tag);
    try { const r = await client.post(`/knowledge/distill-tag?tag=${encodeURIComponent(tag)}`);
      setDistillResult(r.data?.content||''); setIsDistillModalOpen(true); message.success(`标签「${tag}」蒸馏完成`); fetchStats(); }
    catch (e: unknown) { const err = e as {response?:{data?:{detail?:string}}}; message.error(err?.response?.data?.detail||'蒸馏失败'); }
    setDistillingTag(null);
  };

  const handleReprocess = async () => {
    setReprocessing(true);
    try { const r = await client.post('/knowledge/reprocess-existing'); message.success(r.data?.message||'完成'); fetchStats(); fetchFiles(); }
    catch { message.error('重处理失败'); } setReprocessing(false);
  };

  const uploadProps: UploadProps = { name: 'file', multiple: false, showUploadList: false, beforeUpload: (f) => { setUploadFile(f); return false; } };
  const handleUploadConfirm = async () => {
    if (!uploadFile) return; setUploading(true); setUploadProgress(0);
    const fd = new FormData(); fd.append('file', uploadFile);
    try { const res = await client.post('/knowledge/upload', fd, { headers:{'Content-Type':'multipart/form-data'}, onUploadProgress:(e)=>{ if(e.total) setUploadProgress(Math.round(e.loaded/e.total*80)); } });
      setUploadProgress(100); message.success(`上传成功，拆分为 ${res.data?.split_count||1} 条知识`); setUploadFile(null); fetchFiles(); fetchStats(); }
    catch { message.error('上传失败'); } setUploading(false);
  };

  const cols = [
    { title: '标题', dataIndex: 'title', key: 'title', ellipsis: true, render: (t:string,r:KnowledgeItem)=><a onClick={()=>handleViewDetail(r)}>{t}</a> },
    { title: '权限分类', dataIndex: 'category', key: 'category', width: 160,
      render: (c:string, r:KnowledgeItem) => {
        if (!isAdmin) return <Tag color={CAT_COLORS[c]||'default'}>{c}</Tag>;
        const isEditing = editingCatId === r.id;
        if (isEditing) {
          return <Space size={4}>
            <Select size="small" value={editingCatVal} onChange={setEditingCatVal} style={{width:100}} dropdownMatchSelectWidth={false}>
              {Object.keys(CAT_COLORS).map(k=><Option key={k} value={k}><Tag color={CAT_COLORS[k]}>{k}</Tag></Option>)}
            </Select>
            <Button size="small" type="primary" onClick={async()=>{
              try { await client.patch(`/knowledge/${r.id}`, {category:editingCatVal}); message.success('已更新');
                r.category = editingCatVal; setEditingCatId(null); fetchStats(); } catch { message.error('失败'); }
            }}>✓</Button>
            <Button size="small" onClick={()=>setEditingCatId(null)}>✕</Button>
          </Space>;
        }
        return <Tag color={CAT_COLORS[c]||'default'} style={{cursor:'pointer'}} onClick={()=>{setEditingCatId(r.id); setEditingCatVal(c);}}>{c}</Tag>;
      },
    },
    { title: '标签', dataIndex: 'tags', key: 'tags', width: 200, render: (t:string|null)=>t?t.split(',').filter(Boolean).map(k=><Tag key={k} style={{marginBottom:2,cursor:'pointer'}} onClick={()=>setFilterTag(filterTag===k?undefined:k)}>{k}</Tag>):'-' },
    { title: '日期', dataIndex: 'upload_date', key: 'upload_date', width: 110, render: (d:string)=>d?.split('T')[0] },
    { title: '操作', key: 'act', width: 120, render: (_:unknown,r:KnowledgeItem)=>(
      <Space><Button type="link" size="small" onClick={()=>handlePreview(r)}>预览</Button>
        {isAdmin&&<Popconfirm title="删除?" onConfirm={()=>handleDelete(r.id)}><Button type="link" danger size="small">删除</Button></Popconfirm>}
      </Space>)},
  ];

  return (
    <div style={{padding:isMobile?8:16}}>
      {/* Upload */}
      <Card size="small" style={{marginBottom:16,background:'linear-gradient(135deg,#f0f9ff,#e0f2fe)',border:'1px dashed #3b82f6'}}>
        <Row gutter={[12,12]} align="middle">
          <Col flex="auto"><Space direction="vertical" style={{width:'100%'}}>
            <Text strong style={{fontSize:14}}><RobotOutlined style={{color:'#3b82f6',marginRight:6}}/>Hermes 知识库</Text>
            <Text type="secondary" style={{fontSize:12}}>上传文件后 Hermes 自动拆分为多个知识点并打上宽泛标签。同标签达到{kbStats?.distill_threshold||50}条后可蒸馏为 Skill。</Text>
          </Space></Col>
          {!isGuest&&<Col><Space><Upload {...uploadProps}><Button type="primary" icon={<InboxOutlined/>} loading={uploading} size="large">上传文件</Button></Upload>
            {isAdmin&&<Button icon={<ExperimentOutlined/>} loading={reprocessing} onClick={handleReprocess}>重处理已有</Button>}</Space></Col>}
        </Row>
        {uploadFile&&<div style={{marginTop:12,padding:12,background:'#fff',borderRadius:8,display:'flex',alignItems:'center',gap:12}}>
          <Text>{uploadFile.name}</Text><Button type="primary" size="small" onClick={handleUploadConfirm} loading={uploading}>确认上传</Button>
          <Button size="small" onClick={()=>setUploadFile(null)}>取消</Button>
          {uploading&&<Progress percent={uploadProgress} size="small" style={{width:120,margin:0}}/>}</div>}
      </Card>

      {/* Stats */}
      {kbStats&&(<>
        <Row gutter={[12,12]} style={{marginBottom:16}}>
          <Col xs={12} sm={4}><Card size="small"><Statistic title="知识总数" value={kbStats.total} prefix={<BarChartOutlined style={{color:'#3b82f6'}}/>}/></Card></Col>
          <Col xs={12} sm={4}><Card size="small"><Statistic title="标签种类" value={Object.keys(kbStats.tag_raw_counts || {}).length} prefix={<RobotOutlined style={{color:'#7c3aed'}}/>}/></Card></Col>
          <Col xs={24} sm={8}><Card size="small" title="分类(权限)"><Space wrap>
            {Object.entries(kbStats.category_counts||{}).map(([k,v])=><Tag key={k} color={CAT_COLORS[k]||'default'}>{k}:{v as number}</Tag>)}</Space></Card></Col>
          <Col xs={24} sm={8}><Card size="small" title="高频引用"><Space wrap>
            {kbStats.top_called.slice(0,5).map(t=><Tag key={t.id} color="orange">{t.title}({t.call_count})</Tag>)}</Space></Card></Col>
        </Row>

        {/* 标签蒸馏状态 */}
        <Card size="small" title={<Space><ThunderboltOutlined style={{color:'#f59e0b'}}/>标签蒸馏状态（≥{kbStats.distill_threshold}条可蒸馏）</Space>} style={{marginBottom:16}}>
          {Object.entries(kbStats.tag_distill||{}).sort(([,a],[,b])=>b.effective_count-a.effective_count).map(([tag,info],i)=>(
            <Row key={tag} align="middle" gutter={[8,4]} style={{marginBottom:6,borderBottom:'1px solid #f1f5f9',paddingBottom:6}}>
              <Col flex="130px"><Tag color={TAG_COLORS[i%TAG_COLORS.length]} style={{fontSize:13,padding:'2px 8px'}}>{tag}</Tag></Col>
              <Col flex="auto"><Progress percent={info.progress} strokeColor={info.ready?'#10b981':'#f59e0b'} size="small" format={()=>`${info.effective_count.toFixed(0)}/${info.threshold} (原始${info.raw_count}条)`} style={{margin:0}}/></Col>
              <Col>{info.ready?<Button type="primary" size="small" icon={<ThunderboltOutlined/>} loading={distillingTag===tag} onClick={()=>handleDistillTag(tag)}>蒸馏</Button>
                :<Tooltip title={`还差${info.missing}条达到${info.threshold}条门槛`}><Button size="small" disabled icon={<ClockCircleOutlined/>}>待达标({info.missing})</Button></Tooltip>}</Col>
            </Row>))}
        </Card>
      </>)}

      {/* Tab 切换 */}
      {isAdmin && (
        <Space style={{marginBottom:12}}>
          <Button type={showSkills?'default':'primary'} size="small" onClick={()=>setShowSkills(false)} icon={<BarChartOutlined/>}>知识库</Button>
          <Button type={showSkills?'primary':'default'} size="small" onClick={()=>{setShowSkills(true);fetchSkills();}} icon={<ThunderboltOutlined/>}>Skill 管理</Button>
        </Space>
      )}

      {showSkills ? (
        /* ─── Skill 管理 Tab ─── */
        <Card size="small" title={<Space><ThunderboltOutlined style={{color:'#7c3aed'}}/>蒸馏 Skill 管理</Space>}
          extra={<Button size="small" icon={<ReloadOutlined/>} onClick={fetchSkills}>刷新</Button>}>
          {skills.length===0 ? <div style={{padding:24,textAlign:'center',color:'#94a3b8'}}>暂无蒸馏 Skill。标签达标后点击「蒸馏」即可生成。</div>
          : <Table dataSource={skills} rowKey="id" size="small" pagination={false} columns={[
            {title:'Skill',dataIndex:'name',key:'name'},
            {title:'标签',dataIndex:'tag',key:'tag',render:(t:string)=><Tag>{t}</Tag>},
            {title:'建议Agent',dataIndex:'suggested_agent',key:'agent',render:(v:string)=>v?<Tag color="purple">{AGENT_NAMES[v]||v}</Tag>:'-'},
            {title:'状态',dataIndex:'status',key:'status',render:(v:string)=><Tag color={v==='installed'?'green':v==='active'?'blue':'orange'}>{v==='draft'?'草稿':v==='installed'?'已安装':v}</Tag>},
            {title:'时间',dataIndex:'created_at',key:'created_at',render:(d:string)=>d?.split('T')[0]},
            {title:'操作',key:'act',render:(_:unknown,r:DistilledSkill)=><Space>
              <Button size="small" type="link" onClick={()=>{setDistillResult(r.content||'');setIsDistillModalOpen(true);}}>查看</Button>
              {executingId===r.id ? <Space><Input size="small" value={execInstruction} onChange={e=>setExecInstruction(e.target.value)} placeholder="指令..." style={{width:120}}/>
                <Button size="small" type="primary" onClick={async()=>{
                  try { const res = await client.post(`/knowledge/skills/${r.id}/execute?instruction=${encodeURIComponent(execInstruction)}`);
                    setDistillResult(res.data?.execution_result||''); setIsDistillModalOpen(true); fetchSkills(); }
                  catch { message.error('执行失败'); } setExecutingId(null); setExecInstruction(''); }}>执行</Button>
                <Button size="small" onClick={()=>setExecutingId(null)}>取消</Button></Space>
              : <Button size="small" type="primary" onClick={()=>{setExecutingId(r.id);setExecInstruction(r.hermes_recommendation||'');}}>执行/部署</Button>}
              <Popconfirm title="删除?" onConfirm={async()=>{await client.delete(`/knowledge/skills/${r.id}`);fetchSkills();}}><Button size="small" danger>删除</Button></Popconfirm>
            </Space>},
          ]}/>}
        </Card>
      ) : (<>
      {/* File list */}
      <Card size="small" title={<Space><SearchOutlined/>文件列表{filterTag&&<Tag closable onClose={()=>setFilterTag(undefined)}>标签:{filterTag}</Tag>}</Space>}
        extra={<Space><Input.Search size="small" placeholder="搜索" value={searchText} onChange={e=>setSearchText(e.target.value)} onSearch={()=>fetchFiles()} style={{width:180}}/>
          <Button size="small" icon={<ReloadOutlined/>} onClick={()=>{fetchFiles();fetchStats();}}/></Space>}>
        {isMobile?<List dataSource={fileList} loading={loading} renderItem={(item:KnowledgeItem)=>{
          const acts: React.ReactNode[] = [<Button key="v" type="link" size="small" onClick={()=>handlePreview(item)}>预览</Button>];
          if(isAdmin) acts.push(<Button key="d" type="link" danger size="small" onClick={()=>handleDelete(item.id)}>删除</Button>);
          return <List.Item actions={acts}><List.Item.Meta title={item.title} description={<Space><Tag color={CAT_COLORS[item.category]||'default'}>{item.category}</Tag><Text type="secondary">{item.upload_date?.split('T')[0]}</Text></Space>}/></List.Item>;
        }}/>
        :<Table columns={cols} dataSource={fileList} rowKey="id" loading={loading} size="small" pagination={{pageSize:20}} scroll={{x:800}}/>}
      </Card>
      </>)}

      {/* Detail Modal */}
      <Modal title={selectedItem?.title} open={isDetailModalOpen} onCancel={()=>{setIsDetailModalOpen(false);setIsEditingCategory(false);}} width={isMobile?'96%':700} footer={null}>
        {selectedItem&&<Descriptions bordered column={1} size="small">
          <Descriptions.Item label="标题">{selectedItem.title}</Descriptions.Item>
          <Descriptions.Item label="权限分类">{isEditingCategory?<Space><Select value={newCategory} onChange={setNewCategory} style={{width:150}}>
            {Object.keys(CAT_COLORS).map(c=><Option key={c} value={c}>{c}</Option>)}</Select><Button size="small" type="primary" onClick={handleUpdateCategory}>确认</Button><Button size="small" onClick={()=>setIsEditingCategory(false)}>取消</Button></Space>
            :<Space><Tag color={CAT_COLORS[selectedItem.category]||'default'}>{selectedItem.category}</Tag>{isAdmin&&<Button size="small" icon={<EditOutlined/>} onClick={()=>{setIsEditingCategory(true);setNewCategory(selectedItem.category);}}/>}</Space>}</Descriptions.Item>
          <Descriptions.Item label="标签">{selectedItem.tags?selectedItem.tags.split(',').filter(Boolean).map(k=><Tag key={k}>{k}</Tag>):'-'}</Descriptions.Item>
          <Descriptions.Item label="摘要">{selectedItem.content_summary||'-'}</Descriptions.Item>
          <Descriptions.Item label="内容"><div style={{maxHeight:260,overflow:'auto',whiteSpace:'pre-wrap',fontSize:12,background:'#f8fafc',padding:12,borderRadius:6}}>{(selectedItem.parsed_content||'无').slice(0,3000)}</div></Descriptions.Item>
        </Descriptions>}
      </Modal>

      {/* Preview Modal */}
      <Modal title="文件预览" open={isPreviewModalOpen} onCancel={()=>setIsPreviewModalOpen(false)} width={isMobile?'96%':900} footer={null}>
        {previewItem?.previewType === 'pdf' ? (
          <iframe src={previewItem?.previewUrl} style={{width:'100%',height:'70vh',border:'none'}} />
        ) : (
          <div style={{maxHeight:'70vh',overflow:'auto',whiteSpace:'pre-wrap',fontSize:13,lineHeight:1.8,background:'#fff',padding:16,borderRadius:8,border:'1px solid #e2e8f0'}}>
            {previewItem?.previewContent || selectedItem?.parsed_content || '暂无内容'}
          </div>
        )}
      </Modal>

      {/* Distill Modal */}
      <Modal title={<Space><ThunderboltOutlined style={{color:'#f59e0b'}}/>蒸馏结果</Space>} open={isDistillModalOpen} onCancel={()=>setIsDistillModalOpen(false)} width={700} footer={null}>
        <div style={{whiteSpace:'pre-wrap',maxHeight:500,overflow:'auto',background:'#f8fafc',padding:16,borderRadius:8,fontSize:13,lineHeight:1.8}}>{distillResult||'无'}</div>
      </Modal>
    </div>
  );
};

export default KnowledgeBase;
