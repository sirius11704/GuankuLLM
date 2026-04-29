import React, { useState, useEffect } from 'react';
import { Card, Tabs, Button, Table, Input, message, Upload, Space, Divider, Typography, Tag, Alert } from 'antd';
import { CalculatorOutlined, CloudUploadOutlined, RobotOutlined, FileTextOutlined } from '@ant-design/icons';
import client from '../api/client';
import type { CategoryIIFeeResult, InvestmentEstimationResult, CostAnalysisReport } from '../types';
import Markdown from 'react-markdown';

const { Title, Paragraph } = Typography;
const { Dragger } = Upload;

interface CostEstimationProps {
  projectId: number;
  totalInvestment: number; // In Wan Yuan
}

const CostEstimation: React.FC<CostEstimationProps> = ({ projectId, totalInvestment }) => {
  const [activeTab, setActiveTab] = useState('1');
  const [loading, setLoading] = useState(false);
  
  // State for Fees
  const [feeResult, setFeeResult] = useState<CategoryIIFeeResult | null>(null);
  const [inputInvestment, setInputInvestment] = useState<number>(totalInvestment);

  // State for Estimation
  const [estimationResult, setEstimationResult] = useState<InvestmentEstimationResult | null>(null);

  // State for Analysis
  const [analysisReport, setAnalysisReport] = useState<CostAnalysisReport | null>(null);
  const [uploadedFiles, setUploadedFiles] = useState<any[]>([]);
  const [lastFiles, setLastFiles] = useState<string[]>([]); // Files used in last analysis

  useEffect(() => {
      // Fetch latest analysis based on active tab
      let type = '';
      if (activeTab === '3') type = 'budget';
      else if (activeTab === '4') type = 'process';
      else if (activeTab === '5') type = 'settlement';
      
      if (type) {
          fetchLatestAnalysis(type);
      }
  }, [activeTab, projectId]);

  const fetchLatestAnalysis = async (type: string) => {
      setLoading(true);
      try {
          const res = await client.get(`/cost/${projectId}/analysis-result?analysis_type=${type}`);
          if (res.data) {
              setAnalysisReport({
                  project_id: res.data.project_id,
                  analysis_type: res.data.analysis_type,
                  report_content: res.data.report_content
              });
              if (res.data.file_names) {
                  try {
                      const names = JSON.parse(res.data.file_names);
                      setLastFiles(names);
                  } catch (e) {
                      setLastFiles([]);
                  }
              }
          } else {
              setAnalysisReport(null);
              setLastFiles([]);
          }
      } catch (err) {
          console.error("Failed to fetch analysis record", err);
          // Don't show error message to user as it might be just empty
          setAnalysisReport(null);
          setLastFiles([]);
      } finally {
          setLoading(false);
      }
  };

  const handleCalculateFees = async () => {
    setLoading(true);
    try {
      const res = await client.post<CategoryIIFeeResult>(`/cost/${projectId}/calculate-fees?total_investment=${inputInvestment}`);
      setFeeResult(res.data);
      message.success('计算完成');
    } catch (err) {
      message.error('计算失败');
    } finally {
      setLoading(false);
    }
  };

  const handleEstimateInvestment = async () => {
    setLoading(true);
    try {
      const res = await client.post<InvestmentEstimationResult>(`/cost/${projectId}/estimate-investment`);
      setEstimationResult(res.data);
      message.success('估算完成');
    } catch (err) {
      message.error('估算失败');
    } finally {
      setLoading(false);
    }
  };

  const handleAnalyzeCost = async (type: string) => {
    if (uploadedFiles.length === 0) {
      message.warning('请先上传文件');
      return;
    }
    
    setLoading(true);
    const formData = new FormData();
    formData.append('analysis_type', type);
    uploadedFiles.forEach(file => {
      formData.append('files', file.originFileObj);
    });

    try {
      const res = await client.post<CostAnalysisReport>(`/cost/${projectId}/analyze-cost`, formData, {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      });
      setAnalysisReport(res.data);
      
      // Update lastFiles locally
      setLastFiles(uploadedFiles.map(f => f.name));
      
      message.success('分析完成');
    } catch (err) {
      message.error('分析失败');
    } finally {
      setLoading(false);
    }
  };

  const renderFeeCalculation = () => (
    <div>
      <div style={{ marginBottom: 16, display: 'flex', alignItems: 'center' }}>
        <span style={{ marginRight: 8 }}>计算基数（总投资/万元）：</span>
        <Input 
          type="number" 
          value={inputInvestment} 
          onChange={e => setInputInvestment(parseFloat(e.target.value))} 
          style={{ width: 150, marginRight: 16 }} 
        />
        <Button type="primary" icon={<CalculatorOutlined />} onClick={handleCalculateFees} loading={loading}>
          开始测算
        </Button>
      </div>

      {feeResult && (
        <Table
          dataSource={feeResult.fees}
          rowKey="name"
          pagination={false}
          summary={() => {
              const total = feeResult.fees.reduce((sum, item) => sum + item.amount, 0);
              return (
                  <Table.Summary.Row>
                      <Table.Summary.Cell index={0}><b>合计</b></Table.Summary.Cell>
                      <Table.Summary.Cell index={1}><b>{total.toFixed(2)}</b></Table.Summary.Cell>
                      <Table.Summary.Cell index={2}>-</Table.Summary.Cell>
                  </Table.Summary.Row>
              );
          }}
          columns={[
            { title: '费用名称', dataIndex: 'name', key: 'name', width: 150 },
            { title: '金额 (万元)', dataIndex: 'amount', key: 'amount', width: 120, render: (val) => val.toFixed(2) },
            { title: '计算依据/公式', dataIndex: 'formula', key: 'formula' },
          ]}
        />
      )}
    </div>
  );

  const renderInvestmentEstimation = () => (
    <div>
      <div style={{ marginBottom: 16 }}>
        <Button type="primary" icon={<RobotOutlined />} onClick={handleEstimateInvestment} loading={loading}>
          AI 智能估算
        </Button>
      </div>

      {estimationResult && (
        <Card title="估算结果" style={{ marginTop: 16 }}>
            <div style={{ marginBottom: 24 }}>
                <Title level={4}>预估总投资：<span style={{ color: '#cf1322' }}>{estimationResult.estimated_total_investment.toFixed(2)} 万元</span></Title>
                <Space size="large">
                    <span>预估建设面积：{estimationResult.construction_area ? `${estimationResult.construction_area} m²` : '未推算'}</span>
                    <span>预估单方造价：{estimationResult.unit_cost ? `${estimationResult.unit_cost} 元/m²` : '未推算'}</span>
                </Space>
            </div>
            
            <Divider>估算依据</Divider>
            <div style={{ background: '#f5f5f5', padding: 16, borderRadius: 4 }}>
                <Markdown>{estimationResult.calculation_basis}</Markdown>
            </div>

            <Divider>详细估算过程</Divider>
            <div style={{ background: '#f5f5f5', padding: 16, borderRadius: 4 }}>
                <Markdown>{estimationResult.calculation_process}</Markdown>
            </div>
        </Card>
      )}
    </div>
  );

  const renderFileUploader = () => (
      <div>
        <Dragger
            multiple
            fileList={uploadedFiles}
            beforeUpload={() => false} // Prevent auto upload
            onChange={(info) => setUploadedFiles(info.fileList)}
            onRemove={(file) => setUploadedFiles(prev => prev.filter(f => f.uid !== file.uid))}
            style={{ marginBottom: 16 }}
        >
            <p className="ant-upload-drag-icon">
                <CloudUploadOutlined />
            </p>
            <p className="ant-upload-text">点击或拖拽文件到此区域</p>
            <p className="ant-upload-hint">支持 PDF, Excel 格式</p>
        </Dragger>
        
        {/* Show previously analyzed files if no new files uploaded */}
        {uploadedFiles.length === 0 && lastFiles.length > 0 && (
            <div style={{ marginTop: 8, color: '#666' }}>
                <div style={{ fontSize: 12, marginBottom: 4 }}>上次分析使用文件：</div>
                <Space size={[0, 8]} wrap>
                    {lastFiles.map((name, i) => (
                        <Tag icon={<FileTextOutlined />} key={i}>{name}</Tag>
                    ))}
                </Space>
                <div style={{ fontSize: 12, marginTop: 4, color: '#999' }}>（重新上传文件将覆盖当前分析结果）</div>
            </div>
        )}
      </div>
  );

  const renderReportContent = (content: string) => {
      const lines = content.split('\n');
      const elements: React.ReactNode[] = [];
      let currentTableLines: string[] = [];
      let currentTextLines: string[] = [];
      let inTable = false;

      const flushText = () => {
          if (currentTextLines.length > 0) {
              elements.push(
                  <Markdown key={`text-${elements.length}`}>
                      {currentTextLines.join('\n')}
                  </Markdown>
              );
              currentTextLines = [];
          }
      };

      const flushTable = () => {
          if (currentTableLines.length > 0) {
              // Parse table
              // Filter empty lines just in case
              const tableLines = currentTableLines.filter(l => l.trim());
              
              if (tableLines.length >= 2) { // At least header and separator or header and data
                  const headers = tableLines[0].split('|').slice(1, -1).map(h => h.trim());
                  
                  // Try to find data rows. 
                  // If second row is separator (starts with | :-- or | ---), skip it
                  let dataStartIndex = 1;
                  if (tableLines.length > 1 && tableLines[1].trim().match(/^\|[\s:\-\|]+\|$/)) {
                      dataStartIndex = 2;
                  }

                  const rows = tableLines.slice(dataStartIndex).map(line => {
                      // Handle potential escaped pipes? For now simple split
                      return line.split('|').slice(1, -1).map(c => c.trim());
                  });

                  const columns = headers.map((h, i) => ({
                      title: h,
                      dataIndex: i,
                      key: i,
                      width: i === 0 ? 80 : undefined, // First column 'No.' usually small
                      render: (text: string) => {
                          // Replace <br> with newline for markdown rendering
                          // Also handle case where text is undefined
                          const safeText = text || "";
                          const processedText = safeText.replace(/<br\s*\/?>/gi, '\n\n');
                          return (
                              <Markdown components={{
                                  p: ({node, ...props}) => <p style={{margin: 0}} {...props} />
                              }}>
                                  {processedText}
                              </Markdown>
                          );
                      }
                  }));

                  const dataSource = rows.map((row, i) => {
                      const obj: any = { key: i };
                      row.forEach((val, colIndex) => {
                          obj[colIndex] = val;
                      });
                      return obj;
                  });

                  elements.push(
                      <div key={`table-${elements.length}`} style={{ margin: '16px 0', overflowX: 'auto', overflowY: 'hidden' }}>
                          <Table 
                              dataSource={dataSource} 
                              columns={columns} 
                              pagination={false} 
                              bordered 
                              size="small"
                              scroll={{ x: 'max-content' }}
                          />
                      </div>
                  );
              } else {
                  // Not a valid table, render as text
                  elements.push(
                      <Markdown key={`text-fallback-${elements.length}`}>
                          {currentTableLines.join('\n')}
                      </Markdown>
                  );
              }
              currentTableLines = [];
          }
      };

      lines.forEach((line) => {
          const trimmed = line.trim();
          // Heuristic for table row: starts and ends with |
          // Also check if it's not just a code block marker or something
          const isTableRow = trimmed.startsWith('|') && (trimmed.endsWith('|') || trimmed.split('|').length > 2);

          if (isTableRow) {
              if (!inTable) {
                  flushText();
                  inTable = true;
              }
              currentTableLines.push(trimmed);
          } else {
              if (inTable) {
                  flushTable();
                  inTable = false;
              }
              currentTextLines.push(line);
          }
      });

      // Flush remaining buffers
      if (inTable) {
          flushTable();
      } else {
          flushText();
      }

      return elements;
  };

  const renderAnalysis = (type: string, title: string, desc: string) => (
      <div>
          <Title level={4} style={{ marginBottom: 16 }}>{title}</Title>
          <Paragraph>{desc}</Paragraph>
          {renderFileUploader()}
          <Button type="primary" onClick={() => handleAnalyzeCost(type)} loading={loading} style={{ marginBottom: 16 }}>
              开始分析
          </Button>
          
          {analysisReport && analysisReport.analysis_type === type && (
              <Card title="分析报告" extra={<Tag color="blue">已存档</Tag>} style={{ marginTop: 16 }}>
                  {lastFiles.length > 0 && (
                       <Alert 
                         message="本次分析基于以下文件：" 
                         description={lastFiles.join(', ')} 
                         type="info" 
                         showIcon 
                         style={{marginBottom: 16}}
                       />
                  )}
                  {renderReportContent(analysisReport.report_content)}
              </Card>
          )}
      </div>
  );

  return (
    <Card>
      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        type="card"
        items={[
          { 
              key: '1', 
              label: '二类费测算', 
              children: renderFeeCalculation() 
          },
          { 
              key: '2', 
              label: '项目投资估算', 
              children: renderInvestmentEstimation() 
          },
          { 
              key: '3', 
              label: '概算管理分析', 
              children: renderAnalysis('budget', '概算管理', '请上传：设计任务书 (PDF/Excel) 和 概算文件 (PDF/Excel)') 
          },
          { 
              key: '4', 
              label: '过程中管理分析', 
              children: renderAnalysis('process', '过程中管理', '请上传：填价清单 (Excel) 和 过程文件 (进度款/变更/洽商 PDF/Excel)') 
          },
          { 
              key: '5', 
              label: '结算管理分析', 
              children: renderAnalysis('settlement', '结算管理', '请上传：概算文件 (PDF/Excel) 和 结算文件 (PDF/Excel)') 
          },
        ]}
      />
    </Card>
  );
};

export default CostEstimation;
