import React, { useState, useEffect } from 'react';
import { Form, Select, Input, Button, Card, Space, message, Row, Col, DatePicker, Radio, Typography, Divider, Upload } from 'antd';
import { 
    RobotOutlined, 
    SaveOutlined, 
    ArrowLeftOutlined, 
    AudioOutlined, 
    AudioMutedOutlined,
    FileTextOutlined,
    SoundOutlined,
    UploadOutlined
} from '@ant-design/icons';
import client from '../../api/client';
import dayjs from 'dayjs';

const { Option } = Select;
const { TextArea } = Input;
const { Title, Text } = Typography;

interface Project {
    id: number;
    name: string;
}

interface MinutesEditorProps {
    onBack: () => void;
    editDocument?: any;
    onSaveSuccess?: () => void;
}

const MinutesEditor: React.FC<MinutesEditorProps> = ({ onBack, editDocument, onSaveSuccess }) => {
    const [projects, setProjects] = useState<Project[]>([]);
    const [loading, setLoading] = useState(false);
    const [isRecording, setIsRecording] = useState(false);
    const [mediaRecorder, setMediaRecorder] = useState<MediaRecorder | null>(null);
    const [content, setContent] = useState<string>(editDocument?.content || ""); // Final minutes content
    const [mode, setMode] = useState<'manual' | 'audio'>('manual');
    const [form] = Form.useForm();

    useEffect(() => {
        fetchProjects();
        if (editDocument) {
            form.setFieldsValue({
                project_id: editDocument.project_id,
                meeting_topic: editDocument.title.replace(' - 会议纪要', ''),
                content: editDocument.content,
                mode: 'manual'
            });
        }
    }, []);

    const fetchProjects = async () => {
        try {
            const res = await client.get('/projects/');
            setProjects(res.data);
        } catch (err) {
            message.error("无法加载项目列表");
        }
    };

    // --- WAV Encoding Helpers ---
    const writeString = (view: DataView, offset: number, string: string) => {
        for (let i = 0; i < string.length; i++) {
            view.setUint8(offset + i, string.charCodeAt(i));
        }
    };

    const floatTo16BitPCM = (output: DataView, offset: number, input: Float32Array) => {
        for (let i = 0; i < input.length; i++, offset += 2) {
            const s = Math.max(-1, Math.min(1, input[i]));
            output.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7FFF, true);
        }
    };

    const encodeWAV = (samples: Float32Array, sampleRate: number) => {
        const buffer = new ArrayBuffer(44 + samples.length * 2);
        const view = new DataView(buffer);
        
        writeString(view, 0, 'RIFF');
        view.setUint32(4, 36 + samples.length * 2, true);
        writeString(view, 8, 'WAVE');
        writeString(view, 12, 'fmt ');
        view.setUint32(16, 16, true);
        view.setUint16(20, 1, true);
        view.setUint16(22, 1, true);
        view.setUint32(24, sampleRate, true);
        view.setUint32(28, sampleRate * 2, true);
        view.setUint16(32, 2, true);
        view.setUint16(34, 16, true);
        writeString(view, 36, 'data');
        view.setUint32(40, samples.length * 2, true);
        floatTo16BitPCM(view, 44, samples);
        
        return view;
    };

    const [audioContext, setAudioContext] = useState<AudioContext | null>(null);
    const [processor, setProcessor] = useState<ScriptProcessorNode | null>(null);
    const [audioInput, setAudioInput] = useState<MediaStreamAudioSourceNode | null>(null);
    
    // Ref for chunks to avoid closure staleness
    const chunksRef = React.useRef<Float32Array[]>([]);
    
    // Update startRecording to use ref
    const startRecordingWAV = async () => {
         if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
            try {
                const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
                // Use standard AudioContext
                const AudioContextClass = window.AudioContext || (window as any).webkitAudioContext;
                const ctx = new AudioContextClass({ sampleRate: 16000 });
                
                const source = ctx.createMediaStreamSource(stream);
                // ScriptProcessorNode is deprecated but widely supported. AudioWorklet is better but more complex to setup in single file.
                // We keep using ScriptProcessor for now but acknowledge the warning.
                const proc = ctx.createScriptProcessor(4096, 1, 1);
                
                chunksRef.current = [];
                
                proc.onaudioprocess = (e) => {
                    const channelData = e.inputBuffer.getChannelData(0);
                    // Clone data to avoid reference issues
                    chunksRef.current.push(new Float32Array(channelData));
                };
                
                source.connect(proc);
                proc.connect(ctx.destination);
                
                setAudioContext(ctx);
                setAudioInput(source);
                setProcessor(proc);
                setIsRecording(true);
                message.success("开始录音...");
            } catch (err) {
                 console.error(err);
                 message.error("无法启动录音: 您的浏览器或当前HTTP环境不支持录音，请使用下方'上传录音'功能。");
            }
         } else {
             message.error("浏览器不支持录音(需要HTTPS或Localhost)，请使用下方'上传录音'功能。");
         }
    };

    const stopRecordingWAV = async () => {
        if (processor && audioContext) {
            processor.disconnect();
            if (audioInput) audioInput.disconnect();
            await audioContext.close();
            setIsRecording(false);
            
            // Merge chunks
            const length = chunksRef.current.reduce((acc, chunk) => acc + chunk.length, 0);
            const merged = new Float32Array(length);
            let offset = 0;
            for (const chunk of chunksRef.current) {
                merged.set(chunk, offset);
                offset += chunk.length;
            }
            
            // Encode WAV using actual sample rate
            // DashScope supports various sample rates (8k/16k/24k/44.1k/48k etc.)
            // The critical part is that the WAV header MUST match the actual data sample rate.
            const actualSampleRate = audioContext.sampleRate;
            const wavData = encodeWAV(merged, actualSampleRate);
            const blob = new Blob([wavData], { type: 'audio/wav' });
            
            if (blob.size < 100) {
                 message.error("录音过短");
                 return;
            }
            
            await handleTranscribe(blob);
        }
    };

    const startRecording = async () => {
         startRecordingWAV();
    };

    const stopRecording = () => {
         stopRecordingWAV();
    };

    const handleTranscribe = async (audioBlob: Blob) => {
        const formData = new FormData();
        // Use .wav extension
        formData.append('file', audioBlob, 'recording.wav');
        
        try {
            message.loading({ content: '通义听悟正在转录音频...', key: 'transcribe', duration: 0 });
            message.loading({ content: '通义听悟正在转录音频...', key: 'transcribe', duration: 0 });
            const res = await client.post('/editor/transcribe', formData, {
                headers: { 'Content-Type': 'multipart/form-data' }
            });
            
            const transcription = res.data.text;
            
            // Auto fill content for audio mode
            if (mode === 'audio') {
                const currentContent = form.getFieldValue('raw_content') || '';
                form.setFieldsValue({
                    raw_content: currentContent + (currentContent ? '\n' : '') + transcription
                });
                
                // Also trigger AI generation from transcript
                message.success({ content: '转录完成，正在生成纪要...', key: 'transcribe' });
                handleGenerate(transcription); 
            } else {
                // Manual mode just append
                const currentContent = form.getFieldValue('content') || '';
                form.setFieldsValue({
                    content: currentContent + (currentContent ? '\n' : '') + transcription
                });
                message.success({ content: '转录完成', key: 'transcribe' });
            }
            
        } catch (err) {
            console.error(err);
            message.error({ content: '转录失败，请检查后端配置或网络', key: 'transcribe' });
        }
    };

    const toggleRecording = () => {
        if (isRecording) {
            stopRecording();
        } else {
            startRecording();
        }
    };

    const handleGenerate = async (rawInput?: string) => {
        const values = form.getFieldsValue();
        if (!values.project_id || !values.meeting_time || !values.meeting_topic) {
            return message.warning("请完善会议基本信息");
        }
        
        const inputContent = rawInput || values.content || values.raw_content;
        if (!inputContent) return message.warning("请输入会议内容或进行录音");

        setLoading(true);
        try {
            const res = await client.post('/editor/minutes/generate', {
                project_id: values.project_id,
                meeting_time: values.meeting_time ? values.meeting_time.format('YYYY年M月D日 HH:mm') : dayjs().format('YYYY年M月D日 HH:mm'),
                meeting_topic: values.meeting_topic,
                attendees: values.attendees || "详见签到表",
                content: inputContent
            });
            setContent(res.data.minutes);
            message.success("会议纪要生成成功");
        } catch (err) {
            message.error("生成失败");
        } finally {
            setLoading(false);
        }
    };

    const handleSave = async () => {
        if (!content) return message.warning("纪要内容为空，请先生成或撰写");
        const values = form.getFieldsValue();
        
        try {
            if (editDocument) {
                 await client.patch(`/editor/documents/${editDocument.id}`, {
                    title: `${values.meeting_topic} - 会议纪要`,
                    content: content,
                    status: 'Draft',
                    updated_at: new Date().toISOString()
                });
                message.success("会议纪要已更新");
            } else {
                await client.post('/editor/documents', {
                    project_id: values.project_id,
                    module_type: 'Minutes',
                    title: `${values.meeting_topic} - 会议纪要`,
                    content: content,
                    status: 'Draft'
                });
                message.success("会议纪要已保存");
            }
            if (onSaveSuccess) onSaveSuccess();
        } catch (err) {
            message.error("保存失败");
        }
    };

    return (
        <div style={{ padding: '0 12px 24px 12px' }}>
            <div style={{ marginBottom: 16 }}>
                <Button icon={<ArrowLeftOutlined />} onClick={onBack}>
                    返回模块选择
                </Button>
            </div>

            <Row gutter={24}>
                {/* Left Column: Config */}
                <Col span={10}>
                    <Card title="会议信息配置" variant="borderless" styles={{ body: { padding: '24px' } }}>
                        <Form form={form} layout="vertical">
                            <Form.Item name="project_id" label="关联项目" rules={[{ required: true }]}>
                                <Select placeholder="请选择项目" showSearch optionFilterProp="children">
                                    {projects.map(p => (
                                        <Option key={p.id} value={p.id}>{p.name}</Option>
                                    ))}
                                </Select>
                            </Form.Item>

                            <Form.Item name="meeting_time" label="会议时间" rules={[{ required: true }]}>
                                <DatePicker showTime format="YYYY-MM-DD HH:mm" style={{ width: '100%' }} />
                            </Form.Item>

                            <Form.Item name="meeting_topic" label="会议主题" rules={[{ required: true }]}>
                                <Input placeholder="例如：石景山厂房活化利用项目例会" />
                            </Form.Item>

                            <Form.Item name="attendees" label="参会单位及人员" rules={[{ required: true }]}>
                                <TextArea rows={3} placeholder="例如：广安常容有限公司张松、北京诺士诚咨询公司..." />
                            </Form.Item>

                            <Divider />
                            
                            <Form.Item label="生成模式">
                                <Radio.Group value={mode} onChange={e => setMode(e.target.value)} buttonStyle="solid">
                                    <Radio.Button value="manual"><FileTextOutlined /> 手动记录 + AI辅助</Radio.Button>
                                    <Radio.Button value="audio"><SoundOutlined /> 通义听悟语音自动生成</Radio.Button>
                                </Radio.Group>
                            </Form.Item>

                            {mode === 'manual' ? (
                                <Form.Item 
                                    name="content" 
                                    label="会议速记/要点" 
                                    help="请输入会议讨论的原始记录，AI将为您整理成标准纪要格式。"
                                >
                                    <TextArea rows={8} placeholder="1. 讨论了进度滞后问题... 2. 决定增加人手..." />
                                </Form.Item>
                            ) : (
                                <div style={{ textAlign: 'center', padding: '20px 0', background: '#f9f9f9', borderRadius: 8, marginBottom: 24 }}>
                                    <div style={{ marginBottom: 16 }}>
                                        <Button 
                                            type={isRecording ? 'primary' : 'default'} 
                                            danger={isRecording}
                                            shape="circle"
                                            icon={isRecording ? <AudioOutlined spin /> : <AudioOutlined />} 
                                            size="large" 
                                            onClick={toggleRecording}
                                            style={{ width: 80, height: 80, fontSize: 32 }}
                                        />
                                    </div>
                                    <Title level={5}>{isRecording ? '正在录音...' : '点击开始录音'}</Title>
                                    <Text type="secondary">
                                        {isRecording ? '录音结束后将自动上传至通义听悟进行转写' : '支持实时语音转文字，并自动生成会议纪要'}
                                    </Text>
                                    
                                    <div style={{ marginTop: 24 }}>
                                        <Upload 
                                            showUploadList={false}
                                            beforeUpload={(file) => {
                                                handleTranscribe(file);
                                                return false;
                                            }}
                                            accept="audio/*,.wav,.mp3,.m4a"
                                        >
                                            <Button icon={<UploadOutlined />}>无法录音？点击上传音频文件</Button>
                                        </Upload>
                                    </div>

                                    <Form.Item name="raw_content" label="转录文本预览" style={{ marginTop: 16, textAlign: 'left' }}>
                                        <TextArea rows={4} readOnly placeholder="录音转录后的文字将显示在这里..." />
                                    </Form.Item>
                                </div>
                            )}

                            {mode === 'manual' && (
                                <Button type="primary" icon={<RobotOutlined />} onClick={() => handleGenerate()} loading={loading} block size="large">
                                    生成会议纪要
                                </Button>
                            )}
                        </Form>
                    </Card>
                </Col>

                {/* Right Column: Editor */}
                <Col span={14}>
                    <Card 
                        title="纪要编辑器" 
                        bordered={false}
                        extra={
                            <Button type="primary" icon={<SaveOutlined />} onClick={handleSave}>保存文档</Button>
                        }
                        style={{ 
                            position: 'sticky', 
                            top: 24, 
                            height: 'calc(100vh - 48px)',
                            display: 'flex', 
                            flexDirection: 'column' 
                        }}
                        bodyStyle={{ 
                            flex: 1, 
                            display: 'flex', 
                            flexDirection: 'column', 
                            padding: 0 
                        }}
                    >
                         <TextArea 
                            value={content} 
                            onChange={(e) => setContent(e.target.value)} 
                            style={{ 
                                flex: 1, 
                                resize: 'none', 
                                fontSize: '16px', 
                                lineHeight: '1.8',
                                padding: '24px',
                                border: 'none',
                                boxShadow: 'none',
                                outline: 'none'
                            }}
                            placeholder={mode === 'audio' ? "录音结束后，AI生成的完整会议纪要将显示在这里..." : "生成的会议纪要将显示在这里..."} 
                        />
                    </Card>
                </Col>
            </Row>
        </div>
    );
};

export default MinutesEditor;
