import React, { useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  DatePicker,
  Descriptions,
  Empty,
  Form,
  Grid,
  Input,
  InputNumber,
  Modal,
  Progress,
  Radio,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tabs,
  Tag,
  Typography,
  Upload,
  message,
} from 'antd';
import type { UploadFile } from 'antd/es/upload/interface';
import {
  AuditOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  FileDoneOutlined,
  FileTextOutlined,
  GiftOutlined,
  ReadOutlined,
  ReloadOutlined,
  TrophyOutlined,
  UploadOutlined,
} from '@ant-design/icons';
import dayjs, { type Dayjs } from 'dayjs';
import client from '../api/client';
import { useUser, UserRole } from '../context/UserContext';
import { pageContainer, pageToolbar, surfaceCard, ACCENT } from '../styles/utilities';

const { Title, Paragraph, Text } = Typography;
const { TextArea } = Input;
const { useBreakpoint } = Grid;

type RoleScope = 'all' | 'engineer' | 'project_manager' | 'custom';
type ContentType = 'document' | 'video';
type SourceType = 'digital' | 'paper';
type AssignmentStatus = 'pending' | 'in_progress' | 'completed' | 'overdue';
type RecordType =
  | 'document'
  | 'video'
  | 'exam_lesson'
  | 'mock_exam'
  | 'certificate'
  | 'achievement'
  | 'paper'
  | 'internal_sharing'
  | 'overdue_penalty';

interface TrainingUser {
  id: number;
  username: string;
  full_name: string;
  role: string;
  is_active: boolean;
}

interface TrainingMaterialItem {
  id: number;
  title: string;
  description?: string | null;
  content_type: ContentType;
  module_type: 'learning' | 'exam';
  source_type?: SourceType;
  audience?: string;
  due_days?: number;
  duration_minutes?: number;
  lesson_count: number;
  ai_question_enabled: boolean;
  file_name: string;
  file_path: string;
  file_url?: string | null;
  question_count?: number;
}

interface AdminExam {
  id: number;
  name: string;
  description?: string | null;
  registration_start?: string | null;
  registration_end?: string | null;
  exam_date?: string | null;
  passing_score: number;
  lesson_point_value: number;
  mock_exam_point_value: number;
  is_active: boolean;
}

interface TrainingAssignmentItem {
  assignment_id: number;
  material_id: number;
  title: string;
  description?: string | null;
  type: ContentType;
  module_type: 'learning' | 'exam';
  file_name: string;
  file_path: string;
  file_url?: string | null;
  due_at: string;
  status: AssignmentStatus;
  has_questions: boolean;
  question_count: number;
  progress_percent: number;
  completed_lessons: number;
  lesson_count: number;
  duration_minutes: number;
  source_type: SourceType;
  overdue_days: number;
}

interface ExamLessonItem {
  assignment_id?: number | null;
  material_id: number;
  title: string;
  content_type: ContentType;
  file_name?: string;
  file_url?: string | null;
  duration_minutes?: number;
  lesson_count: number;
  progress_percent: number;
  completed_lessons: number;
  status?: AssignmentStatus | null;
}

interface ExamDashboardItem {
  exam_id: number;
  name: string;
  description?: string | null;
  registration_start?: string | null;
  registration_end?: string | null;
  exam_date?: string | null;
  passing_score: number;
  enrolled: boolean;
  registration_open: boolean;
  materials: ExamLessonItem[];
  mock_exam: {
    best_score: number;
    passed: boolean;
    submitted_at?: string;
  };
}

interface PointRule {
  id: number;
  record_type: RecordType;
  rule_name: string;
  points: number;
  description?: string | null;
  requires_approval: boolean;
  is_penalty: boolean;
}

interface PointRecord {
  id: number;
  record_type: RecordType;
  points: number;
  source_label?: string | null;
  remark?: string | null;
  created_at: string;
}

interface AchievementSubmission {
  id: number;
  record_type: RecordType;
  title: string;
  description?: string | null;
  status: 'pending' | 'approved' | 'rejected';
  user_name?: string;
  review_comment?: string | null;
  reviewer_name?: string | null;
  attachment_url?: string | null;
  created_at: string;
  reviewed_at?: string | null;
}

interface DashboardPayload {
  points: number;
  point_rules: PointRule[];
  pending: TrainingAssignmentItem[];
  overdue: TrainingAssignmentItem[];
  completed: TrainingAssignmentItem[];
  exams: ExamDashboardItem[];
}

interface QuestionItem {
  id: number;
  content: string;
  options: string[];
  answer?: string;
  explanation?: string | null;
}

interface QuestionFeedback {
  question_id: number;
  user_answer?: string;
  correct_answer: string;
  is_correct: boolean;
  explanation?: string | null;
}

interface MockExamQuestion {
  id: number;
  content: string;
  options: string[];
  type?: 'single' | 'multiple' | 'judge';
}

interface TrainingAdminStats {
  material_summary: {
    learning: number;
    exam: number;
    document: number;
    video: number;
  };
  assignment_summary: {
    pending: number;
    in_progress: number;
    completed: number;
    overdue: number;
  };
  total_exams: number;
  pending_review: number;
  point_rule_count: number;
  total_points: number;
  user_ranking: Array<{
    user_id: number;
    user_name: string;
    role: string;
    points: number;
  }>;
  exam_stats: Array<{
    exam_id: number;
    name: string;
    enrolled_count: number;
    mock_exam_count: number;
    passed_count: number;
    material_count: number;
  }>;
  user_point_growth: Array<{
    user_id: number;
    user_name: string;
    role: string;
    total_points: number;
    learning_points: number;
    submission_points: number;
    penalty_points: number;
    other_points: number;
    change_count: number;
    last_change_at?: string | null;
  }>;
}

const initialDashboard: DashboardPayload = {
  points: 0,
  point_rules: [],
  pending: [],
  overdue: [],
  completed: [],
  exams: [],
};

const initialAdminStats: TrainingAdminStats = {
  material_summary: { learning: 0, exam: 0, document: 0, video: 0 },
  assignment_summary: { pending: 0, in_progress: 0, completed: 0, overdue: 0 },
  total_exams: 0,
  pending_review: 0,
  point_rule_count: 0,
  total_points: 0,
  user_ranking: [],
  exam_stats: [],
  user_point_growth: [],
};

const audienceLabelMap: Record<string, string> = {
  all: '全员',
  engineer: '专业工程师',
  project_manager: '项目经理',
  custom: '自定义人员',
};

const recordTypeLabelMap: Record<RecordType, string> = {
  document: '学习文档资料',
  video: '学习视频资料',
  exam_lesson: '完成考试课时',
  mock_exam: '通过模拟考试',
  certificate: '取得执业资格证书',
  achievement: '取得专利/软著',
  paper: '发表权威期刊论文',
  internal_sharing: '组织内部学习',
  overdue_penalty: '学习超期扣分',
};

const pointRuleTypeOptions: Array<{
  value: RecordType;
  label: string;
  requiresApproval: boolean;
  isPenalty: boolean;
}> = [
  { value: 'document', label: '学习文档资料', requiresApproval: false, isPenalty: false },
  { value: 'video', label: '学习视频资料', requiresApproval: false, isPenalty: false },
  { value: 'exam_lesson', label: '完成考试课时', requiresApproval: false, isPenalty: false },
  { value: 'mock_exam', label: '通过模拟考试', requiresApproval: false, isPenalty: false },
  { value: 'certificate', label: '取得执业资格证书', requiresApproval: true, isPenalty: false },
  { value: 'achievement', label: '取得专利/软著', requiresApproval: true, isPenalty: false },
  { value: 'paper', label: '发表权威期刊论文', requiresApproval: true, isPenalty: false },
  { value: 'internal_sharing', label: '组织内部学习', requiresApproval: true, isPenalty: false },
  { value: 'overdue_penalty', label: '学习超期扣分', requiresApproval: false, isPenalty: true },
];

const normalizeUpload = (fileList: UploadFile[]): File | null => {
  const origin = fileList[0]?.originFileObj;
  return origin instanceof File ? origin : null;
};

const formatDate = (value?: string | null) => (value ? dayjs(value).format('YYYY-MM-DD') : '未设置');

const extractErrorMessage = (error: unknown, fallback: string) => {
  if (typeof error === 'object' && error !== null && 'response' in error) {
    const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
    if (detail) return detail;
  }
  return fallback;
};

const TrainingSystem: React.FC = () => {
  const { currentUserRole } = useUser();
  const screens = useBreakpoint();
  const isMobile = !screens.md;
  const isAdmin = currentUserRole === UserRole.ADMIN;

  const [loading, setLoading] = useState(false);
  const [dashboardLoading, setDashboardLoading] = useState(false);
  const [adminLoading, setAdminLoading] = useState(false);
  const [dashboard, setDashboard] = useState<DashboardPayload>(initialDashboard);
  const [adminStats, setAdminStats] = useState<TrainingAdminStats>(initialAdminStats);
  const [pointRecords, setPointRecords] = useState<PointRecord[]>([]);
  const [users, setUsers] = useState<TrainingUser[]>([]);
  const [adminMaterials, setAdminMaterials] = useState<TrainingMaterialItem[]>([]);
  const [adminExams, setAdminExams] = useState<AdminExam[]>([]);
  const [pointRules, setPointRules] = useState<PointRule[]>([]);
  const [submissions, setSubmissions] = useState<AchievementSubmission[]>([]);
  const [selectedExamId, setSelectedExamId] = useState<number | null>(null);
  const [examMaterials, setExamMaterials] = useState<TrainingMaterialItem[]>([]);
  const [materialUploadList, setMaterialUploadList] = useState<UploadFile[]>([]);
  const [examUploadList, setExamUploadList] = useState<UploadFile[]>([]);
  const [submissionUploadList, setSubmissionUploadList] = useState<UploadFile[]>([]);
  const [questionModalOpen, setQuestionModalOpen] = useState(false);
  const [questionLoading, setQuestionLoading] = useState(false);
  const [activeAssignment, setActiveAssignment] = useState<TrainingAssignmentItem | null>(null);
  const [questions, setQuestions] = useState<QuestionItem[]>([]);
  const [questionAnswers, setQuestionAnswers] = useState<Record<number, string>>({});
  const [questionFeedback, setQuestionFeedback] = useState<Record<number, QuestionFeedback>>({});
  const [mockExamOpen, setMockExamOpen] = useState(false);
  const [mockExamQuestions, setMockExamQuestions] = useState<MockExamQuestion[]>([]);
  const [mockExamExamId, setMockExamExamId] = useState<number | null>(null);
  const [mockExamAnswers, setMockExamAnswers] = useState<Record<number, string | string[]>>({});
  const [manageExamModalOpen, setManageExamModalOpen] = useState(false);

  const [materialForm] = Form.useForm();
  const [examForm] = Form.useForm();
  const [examMaterialForm] = Form.useForm();
  const [pointRuleForm] = Form.useForm();
  const [submissionForm] = Form.useForm();

  const selectedRoleScope = Form.useWatch<RoleScope>('target_roles', materialForm) || 'all';

  const learningSummary = useMemo(() => {
    const totalOverdueDays = dashboard.overdue.reduce((sum, item) => sum + item.overdue_days, 0);
    const overduePenaltyRule = dashboard.point_rules.find(rule => rule.record_type === 'overdue_penalty');
    const totalDeducted = overduePenaltyRule ? Math.abs(overduePenaltyRule.points) * totalOverdueDays : totalOverdueDays;
    return { totalOverdueDays, totalDeducted };
  }, [dashboard]);

  const approvalSubmissionRules = useMemo(
    () => dashboard.point_rules.filter(rule => rule.requires_approval && !rule.is_penalty),
    [dashboard.point_rules],
  );

  const addablePointRuleTypes = useMemo(
    () => pointRuleTypeOptions.filter(option => !pointRules.some(rule => rule.record_type === option.value)),
    [pointRules],
  );

  const pendingSubmissions = useMemo(
    () => submissions.filter(item => item.status === 'pending'),
    [submissions],
  );

  const reviewedSubmissions = useMemo(
    () => submissions.filter(item => item.status !== 'pending'),
    [submissions],
  );

  const fetchUsers = async () => {
    const res = await client.get<TrainingUser[]>('/users');
    setUsers(res.data.filter(user => user.is_active && user.role !== UserRole.GUEST));
  };

  const fetchAdminData = async () => {
    setAdminLoading(true);
    try {
      const [materialsRes, examsRes, pointRulesRes, submissionsRes, statsRes] = await Promise.all([
        client.get<TrainingMaterialItem[]>('/training/admin/materials'),
        client.get<AdminExam[]>('/training/admin/exams'),
        client.get<PointRule[]>('/training/admin/point-rules'),
        client.get<AchievementSubmission[]>('/training/admin/submissions'),
        client.get<TrainingAdminStats>('/training/admin/stats'),
      ]);
      setAdminMaterials(materialsRes.data);
      setAdminExams(examsRes.data);
      setPointRules(pointRulesRes.data);
      setSubmissions(submissionsRes.data);
      setAdminStats(statsRes.data);
    } catch (error) {
      message.error(extractErrorMessage(error, '加载培训管理数据失败'));
    } finally {
      setAdminLoading(false);
    }
  };

  const fetchDashboard = async () => {
    setDashboardLoading(true);
    try {
      const [dashboardRes, pointRes, submissionRes] = await Promise.all([
        client.get<DashboardPayload>('/training/dashboard'),
        client.get<{ total_points: number; records: PointRecord[] }>('/training/point-records'),
        client.get<AchievementSubmission[]>('/training/submissions/me'),
      ]);
      setDashboard(dashboardRes.data);
      setPointRecords(pointRes.data.records);
      setSubmissions(submissionRes.data);
    } catch (error) {
      message.error(extractErrorMessage(error, '加载学习中心数据失败'));
    } finally {
      setDashboardLoading(false);
    }
  };

  const fetchExamMaterials = async (examId: number) => {
    const res = await client.get<TrainingMaterialItem[]>(`/training/admin/exams/${examId}/materials`);
    setExamMaterials(res.data);
  };

  useEffect(() => {
    if (isAdmin) {
      fetchUsers().catch(() => message.error('加载用户列表失败'));
      fetchAdminData().catch(() => message.error('加载培训管理数据失败'));
    } else {
      fetchDashboard().catch(() => message.error('加载学习中心数据失败'));
    }
  }, [isAdmin]);

  const refreshCurrentView = async () => {
    if (isAdmin) {
      await fetchAdminData();
      if (selectedExamId) {
        await fetchExamMaterials(selectedExamId);
      }
      return;
    }
    await fetchDashboard();
  };

  const handleUploadMaterial = async (values: {
    title: string;
    description?: string;
    content_type: ContentType;
    source_type: SourceType;
    target_roles: RoleScope;
    custom_user_ids?: number[];
    due_days: number;
    duration_minutes?: number;
    lesson_count?: number;
  }) => {
    const file = normalizeUpload(materialUploadList);
    if (!file) {
      message.warning('请上传学习资料文件');
      return;
    }
    const formData = new FormData();
    formData.append('title', values.title);
    formData.append('description', values.description || '');
    formData.append('content_type', values.content_type);
    formData.append('source_type', values.source_type);
    formData.append('target_roles', values.target_roles);
    formData.append('custom_user_ids', JSON.stringify(values.custom_user_ids || []));
    formData.append('due_days', String(values.due_days || 3));
    formData.append('duration_minutes', String(values.duration_minutes || 0));
    formData.append('lesson_count', String(values.lesson_count || 1));
    formData.append('file', file);

    setLoading(true);
    try {
      await client.post('/training/admin/materials', formData);
      message.success('学习资料上传成功');
      materialForm.resetFields();
      setMaterialUploadList([]);
      await fetchAdminData();
    } catch (error) {
      message.error(extractErrorMessage(error, '上传学习资料失败'));
    } finally {
      setLoading(false);
    }
  };

  const handleCreateExam = async (values: {
    name: string;
    description?: string;
    registration_start?: Dayjs;
    registration_end?: Dayjs;
    exam_date?: Dayjs;
    passing_score: number;
    lesson_point_value: number;
    mock_exam_point_value: number;
    is_active?: boolean;
  }) => {
    setLoading(true);
    try {
      await client.post('/training/admin/exams', {
        ...values,
        is_active: values.is_active ?? true,
        registration_start: values.registration_start ? values.registration_start.format('YYYY-MM-DD') : null,
        registration_end: values.registration_end ? values.registration_end.format('YYYY-MM-DD') : null,
        exam_date: values.exam_date ? values.exam_date.format('YYYY-MM-DD') : null,
      });
      message.success('考试科目创建成功');
      examForm.resetFields();
      await fetchAdminData();
    } catch (error) {
      message.error(extractErrorMessage(error, '创建考试科目失败'));
    } finally {
      setLoading(false);
    }
  };

  const handleUploadExamMaterial = async (values: {
    title: string;
    description?: string;
    content_type: ContentType;
    duration_minutes?: number;
    lesson_count?: number;
  }) => {
    if (!selectedExamId) {
      message.warning('请先选择考试科目');
      return;
    }
    const file = normalizeUpload(examUploadList);
    if (!file) {
      message.warning('请上传考试课件文件');
      return;
    }

    const formData = new FormData();
    formData.append('title', values.title);
    formData.append('description', values.description || '');
    formData.append('content_type', values.content_type);
    formData.append('duration_minutes', String(values.duration_minutes || 0));
    formData.append('lesson_count', String(values.lesson_count || 1));
    formData.append('file', file);

    setLoading(true);
    try {
      await client.post(`/training/admin/exams/${selectedExamId}/materials`, formData);
      message.success('考试课件上传成功');
      examMaterialForm.resetFields();
      setExamUploadList([]);
      await fetchExamMaterials(selectedExamId);
      await fetchAdminData();
    } catch (error) {
      message.error(extractErrorMessage(error, '上传考试课件失败'));
    } finally {
      setLoading(false);
    }
  };

  const handleOpenExamManager = async (examId: number) => {
    setSelectedExamId(examId);
    setManageExamModalOpen(true);
    try {
      await fetchExamMaterials(examId);
    } catch (error) {
      message.error(extractErrorMessage(error, '加载考试课件失败'));
    }
  };

  const handleSaveRule = async (ruleId: number, points: number) => {
    try {
      await client.put(`/training/admin/point-rules/${ruleId}`, { points });
      message.success('积分规则已更新');
      await fetchAdminData();
    } catch (error) {
      message.error(extractErrorMessage(error, '保存积分规则失败'));
    }
  };

  const handleCreatePointRule = async (values: {
    record_type: RecordType;
    rule_name: string;
    points: number;
    requires_approval: boolean;
    is_penalty: boolean;
    description?: string;
  }) => {
    try {
      await client.post('/training/admin/point-rules', values);
      message.success('积分规则新增成功');
      pointRuleForm.resetFields();
      await fetchAdminData();
    } catch (error) {
      message.error(extractErrorMessage(error, '新增积分规则失败'));
    }
  };

  const handleReviewSubmission = async (submissionId: number, approve: boolean) => {
    try {
      await client.post(`/training/admin/submissions/${submissionId}/approve`, { approve });
      message.success(approve ? '已审核通过' : '已驳回');
      await fetchAdminData();
    } catch (error) {
      message.error(extractErrorMessage(error, '审核失败'));
    }
  };

  const handleOpenQuestionModal = async (assignment: TrainingAssignmentItem) => {
    setActiveAssignment(assignment);
    setQuestionAnswers({});
    setQuestionFeedback({});
    setQuestionModalOpen(true);
    setQuestionLoading(true);
    try {
      const res = await client.get<QuestionItem[]>(`/training/materials/${assignment.material_id}/questions`);
      setQuestions(res.data);
    } catch (error) {
      message.error(extractErrorMessage(error, '加载试题失败'));
      setQuestionModalOpen(false);
    } finally {
      setQuestionLoading(false);
    }
  };

  const openTrainingMaterial = async (materialId: number, fileName?: string) => {
    try {
      const res = await client.get(`/training/materials/${materialId}/file`, { responseType: 'blob' });
      const blob = new Blob([res.data], { type: res.headers['content-type'] || 'application/octet-stream' });
      const objectUrl = window.URL.createObjectURL(blob);
      const popup = window.open(objectUrl, '_blank', 'noopener,noreferrer');

      if (!popup) {
        const link = document.createElement('a');
        link.href = objectUrl;
        link.download = fileName || 'training-material';
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
      }

      window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 60_000);
    } catch (error) {
      message.error(extractErrorMessage(error, '打开资料失败'));
    }
  };

  const handleSubmitQuestionAnswers = async () => {
    if (!activeAssignment) return;
    try {
      const res = await client.post<{
        success: boolean;
        message?: string;
        feedback?: QuestionFeedback[];
      }>(`/training/assignments/${activeAssignment.assignment_id}/complete`, questionAnswers);
      const feedbackMap = Object.fromEntries((res.data.feedback || []).map(item => [item.question_id, item]));
      setQuestionFeedback(feedbackMap);
      if (res.data.success) {
        message.success(res.data.message || '学习完成');
        setQuestionModalOpen(false);
        await fetchDashboard();
      } else {
        message.warning(res.data.message || '请继续作答');
      }
    } catch (error) {
      message.error(extractErrorMessage(error, '提交答案失败'));
    }
  };

  const handleMarkDocumentComplete = async (assignmentId: number) => {
    try {
      await client.post(`/training/assignments/${assignmentId}/complete`);
      message.success('学习完成');
      await fetchDashboard();
    } catch (error) {
      message.error(extractErrorMessage(error, '提交学习结果失败'));
    }
  };

  const handleAdvanceLesson = async (assignmentId: number, completedLessons: number) => {
    try {
      await client.post(`/training/assignments/${assignmentId}/progress`, {
        completed_lessons: completedLessons + 1,
      });
      message.success('课时进度已更新');
      await fetchDashboard();
    } catch (error) {
      message.error(extractErrorMessage(error, '更新课时失败'));
    }
  };

  const handleEnrollExam = async (examId: number) => {
    try {
      await client.post(`/training/exams/${examId}/enroll`);
      message.success('考试报名成功');
      await fetchDashboard();
    } catch (error) {
      message.error(extractErrorMessage(error, '考试报名失败'));
    }
  };

  const handleStartMockExam = async (examId: number) => {
    try {
      const res = await client.post<MockExamQuestion[]>(`/training/exams/${examId}/mock`);
      if (res.data.length === 0) {
        message.warning('当前题库为空，暂时无法生成模拟试卷');
        return;
      }
      setMockExamExamId(examId);
      setMockExamQuestions(res.data);
      setMockExamAnswers({});
      setMockExamOpen(true);
    } catch (error) {
      message.error(extractErrorMessage(error, '生成模拟试卷失败'));
    }
  };

  const handleSubmitMockExam = async () => {
    if (!mockExamExamId) return;
    const payload = Object.fromEntries(
      Object.entries(mockExamAnswers).map(([key, value]) => [
        key,
        Array.isArray(value) ? value.join(', ') : value,
      ]),
    );
    try {
      const res = await client.post<{ score: number; passed: boolean }>(
        `/training/exams/${mockExamExamId}/mock/submit`,
        payload,
      );
      message.success(res.data.passed ? `模拟考试通过，得分 ${res.data.score}` : `模拟考试完成，得分 ${res.data.score}`);
      setMockExamOpen(false);
      await fetchDashboard();
    } catch (error) {
      message.error(extractErrorMessage(error, '提交模拟考试失败'));
    }
  };

  const handleSubmitAchievement = async (values: {
    title: string;
    record_type: RecordType;
    description?: string;
  }) => {
    const formData = new FormData();
    formData.append('title', values.title);
    formData.append('record_type', values.record_type);
    formData.append('description', values.description || '');
    const file = normalizeUpload(submissionUploadList);
    if (file) {
      formData.append('file', file);
    }
    setLoading(true);
    try {
      await client.post('/training/submissions', formData);
      message.success('申报已提交');
      submissionForm.resetFields();
      setSubmissionUploadList([]);
      await fetchDashboard();
    } catch (error) {
      message.error(extractErrorMessage(error, '提交申报失败'));
    } finally {
      setLoading(false);
    }
  };

  const renderLearningActions = (item: TrainingAssignmentItem) => (
    <Space wrap>
      <Button onClick={() => openTrainingMaterial(item.material_id, item.file_name)}>
        查看资料
      </Button>
      {item.type === 'document' && item.has_questions ? (
        <Button type="primary" onClick={() => handleOpenQuestionModal(item)}>
          开始答题
        </Button>
      ) : item.type === 'video' ? (
        <Button
          type="primary"
          disabled={item.completed_lessons >= item.lesson_count}
          onClick={() => handleAdvanceLesson(item.assignment_id, item.completed_lessons)}
        >
          完成 1 个课时
        </Button>
      ) : (
        <Button type="primary" onClick={() => handleMarkDocumentComplete(item.assignment_id)}>
          标记完成
        </Button>
      )}
    </Space>
  );

  const renderAssignmentCard = (item: TrainingAssignmentItem) => (
    <Card key={item.assignment_id} style={{ marginBottom: 16 }}>
      <Space direction="vertical" style={{ width: '100%' }} size={12}>
        <Space wrap>
          <Text strong>{item.title}</Text>
          <Tag color={item.type === 'document' ? 'blue' : 'purple'}>
            {item.type === 'document' ? '文档资料' : '视频资料'}
          </Tag>
          {item.status === 'overdue' && <Tag color="red">已超期 {item.overdue_days} 天</Tag>}
        </Space>
        <Paragraph style={{ marginBottom: 0 }}>{item.description || '暂无说明'}</Paragraph>
        <Descriptions size="small" column={isMobile ? 1 : 3}>
          <Descriptions.Item label="截止时间">{formatDate(item.due_at)}</Descriptions.Item>
          <Descriptions.Item label="资料来源">{item.source_type === 'paper' ? '纸质' : '电子'}</Descriptions.Item>
          <Descriptions.Item label="学习进度">{item.progress_percent}%</Descriptions.Item>
          <Descriptions.Item label="课时/题目">
            {item.type === 'video' ? `${item.completed_lessons}/${item.lesson_count} 课时` : `${item.question_count} 题`}
          </Descriptions.Item>
        </Descriptions>
        <Progress percent={item.progress_percent} />
        {item.status === 'overdue' && (
          <Alert
            type="warning"
            showIcon
            message={`该任务已超期 ${item.overdue_days} 天，系统会持续扣分，直到完成学习。`}
          />
        )}
        {renderLearningActions(item)}
      </Space>
    </Card>
  );

  const adminTabs = [
    {
      key: 'overview',
      label: <span><AuditOutlined />统计看板</span>,
      children: (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Row gutter={[16, 16]}>
            <Col xs={24} sm={12} xl={6}><Card loading={adminLoading}><Statistic title="学习资料数" value={adminStats.material_summary.learning} /></Card></Col>
            <Col xs={24} sm={12} xl={6}><Card loading={adminLoading}><Statistic title="考试科目数" value={adminStats.total_exams} /></Card></Col>
            <Col xs={24} sm={12} xl={6}><Card loading={adminLoading}><Statistic title="待审核申报" value={adminStats.pending_review} /></Card></Col>
            <Col xs={24} sm={12} xl={6}><Card loading={adminLoading}><Statistic title="积分规则数" value={adminStats.point_rule_count} /></Card></Col>
          </Row>
          <Row gutter={[16, 16]}>
            <Col xs={24} xl={12}>
              <Card title="学习任务状态" loading={adminLoading}>
                <Descriptions column={2} size="small">
                  <Descriptions.Item label="待学习">{adminStats.assignment_summary.pending}</Descriptions.Item>
                  <Descriptions.Item label="学习中">{adminStats.assignment_summary.in_progress}</Descriptions.Item>
                  <Descriptions.Item label="已完成">{adminStats.assignment_summary.completed}</Descriptions.Item>
                  <Descriptions.Item label="已超期">{adminStats.assignment_summary.overdue}</Descriptions.Item>
                  <Descriptions.Item label="文档资料">{adminStats.material_summary.document}</Descriptions.Item>
                  <Descriptions.Item label="视频资料">{adminStats.material_summary.video}</Descriptions.Item>
                </Descriptions>
              </Card>
            </Col>
            <Col xs={24} xl={12}>
              <Card title="积分排行 Top10" loading={adminLoading}>
                <Table
                  rowKey="user_id"
                  dataSource={adminStats.user_ranking}
                  pagination={false}
                  columns={[
                    { title: '姓名', dataIndex: 'user_name' },
                    { title: '角色', dataIndex: 'role' },
                    { title: '积分', dataIndex: 'points' },
                  ]}
                />
              </Card>
            </Col>
          </Row>
          <Card title="考试参与统计" loading={adminLoading}>
            <Table
              rowKey="exam_id"
              dataSource={adminStats.exam_stats}
              pagination={{ pageSize: 6 }}
              columns={[
                { title: '考试科目', dataIndex: 'name' },
                { title: '报名人数', dataIndex: 'enrolled_count' },
                { title: '模考次数', dataIndex: 'mock_exam_count' },
                { title: '通过人数', dataIndex: 'passed_count' },
                { title: '课件数量', dataIndex: 'material_count' },
              ]}
            />
          </Card>
          <Card title="个人积分增长情况" loading={adminLoading}>
            <Table
              rowKey="user_id"
              dataSource={adminStats.user_point_growth}
              pagination={{ pageSize: 8 }}
              columns={[
                { title: '姓名', dataIndex: 'user_name' },
                { title: '角色', dataIndex: 'role' },
                { title: '当前积分', dataIndex: 'total_points' },
                { title: '学习/课时累计', dataIndex: 'learning_points' },
                { title: '成果审核累计', dataIndex: 'submission_points' },
                { title: '扣分累计', dataIndex: 'penalty_points' },
                { title: '其他变动', dataIndex: 'other_points' },
                { title: '变动次数', dataIndex: 'change_count' },
                { title: '最近变动', dataIndex: 'last_change_at', render: (value?: string | null) => value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '-' },
              ]}
            />
          </Card>
        </Space>
      ),
    },
    {
      key: 'materials',
      label: <span><ReadOutlined />学习资料管理</span>,
      children: (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card title="上传并分配学习资料" loading={loading}>
            <Form
              form={materialForm}
              layout="vertical"
              onFinish={handleUploadMaterial}
              initialValues={{
                content_type: 'document',
                source_type: 'digital',
                target_roles: 'all',
                due_days: 3,
                lesson_count: 1,
                duration_minutes: 0,
              }}
            >
              <Row gutter={16}>
                <Col xs={24} md={12}>
                  <Form.Item name="title" label="资料标题" rules={[{ required: true, message: '请输入资料标题' }]}>
                    <Input />
                  </Form.Item>
                </Col>
                <Col xs={24} md={12}>
                  <Form.Item name="content_type" label="资料类型" rules={[{ required: true }]}>
                    <Select options={[{ value: 'document', label: '文档资料' }, { value: 'video', label: '视频资料' }]} />
                  </Form.Item>
                </Col>
                <Col xs={24}>
                  <Form.Item name="description" label="资料说明">
                    <TextArea rows={3} />
                  </Form.Item>
                </Col>
                <Col xs={24} md={8}>
                  <Form.Item name="source_type" label="资料来源">
                    <Select options={[{ value: 'digital', label: '电子资料' }, { value: 'paper', label: '纸质资料' }]} />
                  </Form.Item>
                </Col>
                <Col xs={24} md={8}>
                  <Form.Item name="target_roles" label="学习对象">
                    <Select
                      options={[
                        { value: 'all', label: '全选全部人员' },
                        { value: 'engineer', label: '全选专业工程师' },
                        { value: 'project_manager', label: '全选项目经理' },
                        { value: 'custom', label: '自定义人员' },
                      ]}
                    />
                  </Form.Item>
                </Col>
                <Col xs={24} md={8}>
                  <Form.Item name="due_days" label="完成时限（天）">
                    <InputNumber min={1} max={365} style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                {selectedRoleScope === 'custom' && (
                  <Col xs={24}>
                    <Form.Item name="custom_user_ids" label="指定学习人员" rules={[{ required: true, message: '请选择学习人员' }]}>
                      <Select
                        mode="multiple"
                        options={users.map(user => ({ value: user.id, label: `${user.full_name}（${user.role}）` }))}
                      />
                    </Form.Item>
                  </Col>
                )}
                <Col xs={24} md={12}>
                  <Form.Item name="lesson_count" label="课时数">
                    <InputNumber min={1} max={999} style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                <Col xs={24} md={12}>
                  <Form.Item name="duration_minutes" label="时长（分钟）">
                    <InputNumber min={0} max={10000} style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                <Col xs={24}>
                  <Form.Item label="上传文件" required>
                    <Upload beforeUpload={() => false} maxCount={1} fileList={materialUploadList} onChange={({ fileList }) => setMaterialUploadList(fileList)}>
                      <Button icon={<UploadOutlined />}>选择资料文件</Button>
                    </Upload>
                  </Form.Item>
                </Col>
              </Row>
              <Button type="primary" htmlType="submit" loading={loading}>上传并分配</Button>
            </Form>
          </Card>

          <Card title="现有学习资料" extra={<Button icon={<ReloadOutlined />} onClick={fetchAdminData}>刷新</Button>} loading={adminLoading}>
            <Table
              rowKey="id"
              dataSource={adminMaterials}
              pagination={{ pageSize: 6 }}
              columns={[
                { title: '标题', dataIndex: 'title' },
                { title: '类型', dataIndex: 'content_type', render: (value: ContentType) => value === 'document' ? '文档' : '视频' },
                { title: '来源', dataIndex: 'source_type', render: (value?: SourceType) => value === 'paper' ? '纸质' : '电子' },
                { title: '学习对象', dataIndex: 'audience', render: (value?: string) => audienceLabelMap[value || 'all'] || value },
                { title: '课时', dataIndex: 'lesson_count' },
                { title: '题目数', dataIndex: 'question_count', render: (value?: number) => value ?? 0 },
                {
                  title: '操作',
                  render: (_: unknown, record: TrainingMaterialItem) => (
                    <Button onClick={() => openTrainingMaterial(record.id, record.file_name)}>查看资料</Button>
                  ),
                },
              ]}
            />
          </Card>
        </Space>
      ),
    },
    {
      key: 'exams',
      label: <span><FileTextOutlined />工程师考试管理</span>,
      children: (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card title="新建考试科目" loading={loading}>
            <Form
              form={examForm}
              layout="vertical"
              onFinish={handleCreateExam}
              initialValues={{ passing_score: 60, lesson_point_value: 1, mock_exam_point_value: 1, is_active: true }}
            >
              <Row gutter={16}>
                <Col xs={24} md={12}>
                  <Form.Item name="name" label="考试科目名称" rules={[{ required: true, message: '请输入科目名称' }]}>
                    <Input />
                  </Form.Item>
                </Col>
                <Col xs={24} md={12}>
                  <Form.Item name="passing_score" label="及格分">
                    <InputNumber min={1} max={100} style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                <Col xs={24}>
                  <Form.Item name="description" label="考试说明">
                    <TextArea rows={3} />
                  </Form.Item>
                </Col>
                <Col xs={24} md={8}><Form.Item name="registration_start" label="报名开始日期"><DatePicker style={{ width: '100%' }} /></Form.Item></Col>
                <Col xs={24} md={8}><Form.Item name="registration_end" label="报名截止日期"><DatePicker style={{ width: '100%' }} /></Form.Item></Col>
                <Col xs={24} md={8}><Form.Item name="exam_date" label="考试日期"><DatePicker style={{ width: '100%' }} /></Form.Item></Col>
                <Col xs={24} md={12}><Form.Item name="lesson_point_value" label="每课时积分"><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
                <Col xs={24} md={12}><Form.Item name="mock_exam_point_value" label="模考通过积分"><InputNumber min={0} max={100} style={{ width: '100%' }} /></Form.Item></Col>
              </Row>
              <Button type="primary" htmlType="submit" loading={loading}>创建考试科目</Button>
            </Form>
          </Card>

          <Card title="考试科目列表" extra={<Button icon={<ReloadOutlined />} onClick={fetchAdminData}>刷新</Button>} loading={adminLoading}>
            <Table
              rowKey="id"
              dataSource={adminExams}
              pagination={{ pageSize: 6 }}
              columns={[
                { title: '科目名称', dataIndex: 'name' },
                { title: '报名时间', render: (_: unknown, record: AdminExam) => `${formatDate(record.registration_start)} 至 ${formatDate(record.registration_end)}` },
                { title: '考试日期', dataIndex: 'exam_date', render: (value?: string | null) => formatDate(value) },
                { title: '及格分', dataIndex: 'passing_score' },
                { title: '状态', dataIndex: 'is_active', render: (value: boolean) => value ? '启用' : '停用' },
                {
                  title: '操作',
                  render: (_: unknown, record: AdminExam) => (
                    <Button type="primary" onClick={() => handleOpenExamManager(record.id)}>管理课件与题库</Button>
                  ),
                },
              ]}
            />
          </Card>
        </Space>
      ),
    },
    {
      key: 'points',
      label: <span><GiftOutlined />积分规则管理</span>,
      children: (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card title="新增积分规则" loading={adminLoading}>
            <Form
              form={pointRuleForm}
              layout="vertical"
              onFinish={handleCreatePointRule}
              initialValues={{ points: 1, requires_approval: false, is_penalty: false }}
              onValuesChange={(changedValues) => {
                if (changedValues.record_type) {
                  const matched = pointRuleTypeOptions.find(item => item.value === changedValues.record_type);
                  if (matched) {
                    pointRuleForm.setFieldsValue({
                      rule_name: matched.label,
                      requires_approval: matched.requiresApproval,
                      is_penalty: matched.isPenalty,
                    });
                  }
                }
              }}
            >
              <Row gutter={16}>
                <Col xs={24} md={8}>
                  <Form.Item name="record_type" label="规则类型" rules={[{ required: true, message: '请选择规则类型' }]}>
                    <Select
                      options={addablePointRuleTypes.map(item => ({ value: item.value, label: item.label }))}
                      disabled={addablePointRuleTypes.length === 0}
                    />
                  </Form.Item>
                </Col>
                <Col xs={24} md={8}>
                  <Form.Item name="rule_name" label="规则名称" rules={[{ required: true, message: '请输入规则名称' }]}>
                    <Input />
                  </Form.Item>
                </Col>
                <Col xs={24} md={8}>
                  <Form.Item name="points" label="分值" rules={[{ required: true, message: '请输入分值' }]}>
                    <InputNumber style={{ width: '100%' }} />
                  </Form.Item>
                </Col>
                <Col xs={24} md={12}>
                  <Form.Item name="requires_approval" valuePropName="checked">
                    <Checkbox>需要审核后发分</Checkbox>
                  </Form.Item>
                </Col>
                <Col xs={24} md={12}>
                  <Form.Item name="is_penalty" valuePropName="checked">
                    <Checkbox>这是扣分规则</Checkbox>
                  </Form.Item>
                </Col>
                <Col xs={24}>
                  <Form.Item name="description" label="说明">
                    <TextArea rows={2} />
                  </Form.Item>
                </Col>
              </Row>
              <Space wrap>
                <Button type="primary" htmlType="submit" disabled={addablePointRuleTypes.length === 0}>新增规则</Button>
                {addablePointRuleTypes.length === 0 && <Text type="secondary">当前预设规则已全部存在，可直接修改下方分值。</Text>}
              </Space>
            </Form>
          </Card>

          <Card title="积分规则列表" loading={adminLoading}>
            <Table
              rowKey="id"
              dataSource={pointRules}
              pagination={false}
              columns={[
                { title: '规则名称', dataIndex: 'rule_name' },
                { title: '对应事项', dataIndex: 'record_type', render: (value: RecordType) => recordTypeLabelMap[value] || value },
                {
                  title: '分值',
                  render: (_: unknown, record: PointRule) => (
                    <Space>
                      <InputNumber
                        value={record.points}
                        onChange={(value) => {
                          setPointRules(prev => prev.map(item => item.id === record.id ? { ...item, points: Number(value ?? 0) } : item));
                        }}
                      />
                      <Button type="primary" onClick={() => handleSaveRule(record.id, record.points)}>保存</Button>
                    </Space>
                  ),
                },
                { title: '审批', dataIndex: 'requires_approval', render: (value: boolean) => value ? '需审核' : '自动发分' },
                { title: '说明', dataIndex: 'description', render: (value?: string | null) => value || '-' },
              ]}
            />
          </Card>
        </Space>
      ),
    },
    {
      key: 'submissions',
      label: <span><FileDoneOutlined />成果审核</span>,
      children: (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card title="待审核成果申报" extra={<Button icon={<ReloadOutlined />} onClick={fetchAdminData}>刷新</Button>} loading={adminLoading}>
            <Table
              rowKey="id"
              dataSource={pendingSubmissions}
              pagination={{ pageSize: 6 }}
              locale={{ emptyText: '暂无待审核记录' }}
              columns={[
                { title: '申报人', dataIndex: 'user_name', render: (value?: string) => value || '-' },
                { title: '标题', dataIndex: 'title' },
                { title: '类型', dataIndex: 'record_type', render: (value: RecordType) => recordTypeLabelMap[value] || value },
                { title: '提交时间', dataIndex: 'created_at', render: (value: string) => formatDate(value) },
                {
                  title: '附件',
                  render: (_: unknown, record: AchievementSubmission) => (
                    <Button href={record.attachment_url || undefined} target="_blank" disabled={!record.attachment_url}>查看附件</Button>
                  ),
                },
                {
                  title: '操作',
                  render: (_: unknown, record: AchievementSubmission) => (
                    <Space wrap>
                      <Button type="primary" onClick={() => handleReviewSubmission(record.id, true)}>通过</Button>
                      <Button danger onClick={() => handleReviewSubmission(record.id, false)}>驳回</Button>
                    </Space>
                  ),
                },
              ]}
            />
          </Card>
          <Card title="历史审核情况" loading={adminLoading}>
            <Table
              rowKey="id"
              dataSource={reviewedSubmissions}
              pagination={{ pageSize: 8 }}
              locale={{ emptyText: '暂无历史审核记录' }}
              columns={[
                { title: '申报人', dataIndex: 'user_name', render: (value?: string) => value || '-' },
                { title: '标题', dataIndex: 'title' },
                { title: '类型', dataIndex: 'record_type', render: (value: RecordType) => recordTypeLabelMap[value] || value },
                { title: '审核结果', dataIndex: 'status', render: (value: string) => <Tag color={value === 'approved' ? 'green' : 'red'}>{value === 'approved' ? '已通过' : '已驳回'}</Tag> },
                { title: '审核人', dataIndex: 'reviewer_name', render: (value?: string | null) => value || '-' },
                { title: '审核时间', dataIndex: 'reviewed_at', render: (value?: string | null) => value ? dayjs(value).format('YYYY-MM-DD HH:mm') : '-' },
                { title: '审核意见', dataIndex: 'review_comment', render: (value?: string | null) => value || '-' },
              ]}
            />
          </Card>
        </Space>
      ),
    },
  ];

  const employeeTabs = [
    {
      key: 'learning',
      label: <span><ReadOutlined />我的学习任务</span>,
      children: (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Alert showIcon type="info" message="学习规则说明" description="文档与视频资料完成后可自动加分；超期未完成将按规则持续扣分，直至学习完成。" />
          <Card title={`待学习资料（${dashboard.pending.length}）`} loading={dashboardLoading}>
            {dashboard.pending.length > 0 ? dashboard.pending.map(renderAssignmentCard) : <Empty description="暂无待学习资料" />}
          </Card>
          <Card title={`已超期资料（${dashboard.overdue.length}）`} loading={dashboardLoading}>
            {dashboard.overdue.length > 0 ? dashboard.overdue.map(renderAssignmentCard) : <Empty description="暂无超期任务" />}
          </Card>
          <Card title={`已完成资料（${dashboard.completed.length}）`} loading={dashboardLoading}>
            {dashboard.completed.length > 0 ? dashboard.completed.map(renderAssignmentCard) : <Empty description="暂无已完成记录" />}
          </Card>
        </Space>
      ),
    },
    {
      key: 'exams',
      label: <span><TrophyOutlined />工程师考试</span>,
      children: (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          {dashboard.exams.length > 0 ? dashboard.exams.map(exam => (
            <Card key={exam.exam_id} title={exam.name} extra={<Text type="secondary">考试日期：{formatDate(exam.exam_date)}</Text>}>
              <Space direction="vertical" style={{ width: '100%' }} size={12}>
                <Paragraph style={{ marginBottom: 0 }}>{exam.description || '暂无考试说明'}</Paragraph>
                <Descriptions size="small" column={isMobile ? 1 : 3}>
                  <Descriptions.Item label="报名时间">{`${formatDate(exam.registration_start)} 至 ${formatDate(exam.registration_end)}`}</Descriptions.Item>
                  <Descriptions.Item label="及格分">{exam.passing_score} 分</Descriptions.Item>
                  <Descriptions.Item label="最佳成绩">{exam.mock_exam.best_score || 0} 分</Descriptions.Item>
                </Descriptions>
                <Space wrap>
                  {!exam.enrolled && (
                    <Button type="primary" disabled={!exam.registration_open} onClick={() => handleEnrollExam(exam.exam_id)}>
                      {exam.registration_open ? '报名参加考试' : '当前不在报名期'}
                    </Button>
                  )}
                  <Button onClick={() => handleStartMockExam(exam.exam_id)} disabled={!exam.enrolled}>进入模拟考试</Button>
                  {exam.enrolled && <Tag color="green">已报名</Tag>}
                  {exam.mock_exam.passed && <Tag color="gold">模拟考试已通过</Tag>}
                </Space>
                <Title level={5} style={{ marginBottom: 0 }}>考试课件</Title>
                {exam.materials.length > 0 ? exam.materials.map(material => (
                  <Card key={material.material_id} type="inner" title={material.title}>
                    <Space direction="vertical" style={{ width: '100%' }}>
                      <Descriptions size="small" column={isMobile ? 1 : 3}>
                        <Descriptions.Item label="课时">{`${material.completed_lessons}/${material.lesson_count}`}</Descriptions.Item>
                        <Descriptions.Item label="进度">{material.progress_percent}%</Descriptions.Item>
                        <Descriptions.Item label="时长">{material.duration_minutes || 0} 分钟</Descriptions.Item>
                      </Descriptions>
                      <Progress percent={material.progress_percent} />
                      <Space wrap>
                        <Button onClick={() => openTrainingMaterial(material.material_id, material.file_name || material.title)}>查看课件</Button>
                        {material.assignment_id && (
                          <Button
                            type="primary"
                            disabled={material.completed_lessons >= material.lesson_count}
                            onClick={() => handleAdvanceLesson(material.assignment_id as number, material.completed_lessons)}
                          >
                            完成 1 个课时
                          </Button>
                        )}
                      </Space>
                    </Space>
                  </Card>
                )) : <Empty description="当前考试尚未上传学习课件" />}
              </Space>
            </Card>
          )) : <Empty description="暂无可报名的工程师考试科目" />}
        </Space>
      ),
    },
    {
      key: 'achievements',
      label: <span><FileDoneOutlined />成果申报</span>,
      children: (
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Card title="提交个人成果申报" loading={loading}>
            <Form form={submissionForm} layout="vertical" onFinish={handleSubmitAchievement}>
              <Row gutter={16}>
                <Col xs={24} md={12}>
                  <Form.Item name="record_type" label="申报类型" rules={[{ required: true, message: '请选择申报类型' }]}>
                    <Select
                      placeholder="请选择管理员配置的申报积分项"
                      options={approvalSubmissionRules.map(rule => ({
                        value: rule.record_type,
                        label: `${rule.rule_name}（${rule.points > 0 ? `+${rule.points}` : rule.points} 分）`,
                      }))}
                    />
                  </Form.Item>
                </Col>
                <Col xs={24} md={12}>
                  <Form.Item name="title" label="申报标题" rules={[{ required: true, message: '请输入申报标题' }]}>
                    <Input />
                  </Form.Item>
                </Col>
                <Col xs={24}>
                  <Form.Item name="description" label="情况说明">
                    <TextArea rows={3} />
                  </Form.Item>
                </Col>
                <Col xs={24}>
                  <Form.Item label="证明附件">
                    <Upload beforeUpload={() => false} maxCount={1} fileList={submissionUploadList} onChange={({ fileList }) => setSubmissionUploadList(fileList)}>
                      <Button icon={<UploadOutlined />}>上传证明材料</Button>
                    </Upload>
                  </Form.Item>
                </Col>
              </Row>
              {approvalSubmissionRules.length === 0 && (
                <Alert
                  style={{ marginBottom: 16 }}
                  type="warning"
                  showIcon
                  message="当前暂无可申报积分规则"
                  description="请先由管理员在积分规则管理中配置需要审核的积分事项。"
                />
              )}
              <Button type="primary" htmlType="submit" loading={loading} disabled={approvalSubmissionRules.length === 0}>提交审核</Button>
            </Form>
          </Card>

          <Card title="我的申报记录" loading={dashboardLoading}>
            <Table
              rowKey="id"
              dataSource={submissions}
              pagination={{ pageSize: 6 }}
              columns={[
                { title: '标题', dataIndex: 'title' },
                { title: '类型', dataIndex: 'record_type', render: (value: RecordType) => recordTypeLabelMap[value] || value },
                { title: '状态', dataIndex: 'status', render: (value: string) => {
                  const statusLabel: Record<string, string> = { pending: '待审核', approved: '已通过', rejected: '已驳回' };
                  return <Tag color={value === 'approved' ? 'green' : value === 'rejected' ? 'red' : 'gold'}>{statusLabel[value] || value}</Tag>;
                } },
                { title: '审核人', dataIndex: 'reviewer_name', render: (value?: string | null) => value || '-' },
                { title: '审核意见', dataIndex: 'review_comment', render: (value?: string | null) => value || '-' },
                {
                  title: '附件',
                  render: (_: unknown, record: AchievementSubmission) => (
                    <Button href={record.attachment_url || undefined} target="_blank" disabled={!record.attachment_url}>查看</Button>
                  ),
                },
              ]}
            />
          </Card>
        </Space>
      ),
    },
    {
      key: 'points',
      label: <span><GiftOutlined />积分明细</span>,
      children: (
        <Card title="积分流水" extra={<Button icon={<ReloadOutlined />} onClick={fetchDashboard}>刷新</Button>} loading={dashboardLoading}>
          <Table
            rowKey="id"
            dataSource={pointRecords}
            pagination={{ pageSize: 8 }}
            columns={[
              { title: '时间', dataIndex: 'created_at', render: (value: string) => dayjs(value).format('YYYY-MM-DD HH:mm') },
              { title: '事项', dataIndex: 'record_type', render: (value: RecordType) => recordTypeLabelMap[value] || value },
              { title: '来源', dataIndex: 'source_label', render: (value?: string | null) => value || '-' },
              { title: '说明', dataIndex: 'remark', render: (value?: string | null) => value || '-' },
              { title: '分值', dataIndex: 'points', render: (value: number) => <Text style={{ color: value >= 0 ? '#1677ff' : '#cf1322' }}>{value > 0 ? `+${value}` : value}</Text> },
            ]}
          />
        </Card>
      ),
    },
  ];

  return (
    <div style={pageContainer(isMobile)}>
      <div style={pageToolbar(isMobile)}>
        <div>
          <Title level={isMobile ? 4 : 3} style={{ marginBottom: 6, fontWeight: 700 }}>
            {isAdmin ? '培训管理中心' : '个人学习中心'}
          </Title>
          <Paragraph type="secondary" style={{ marginBottom: 0 }}>
            {isAdmin
              ? '统一管理学习资料、考试科目、积分规则和成果审核。'
              : '查看当前积分、完成资料学习、参与工程师考试并提交成果申报。'}
        </Paragraph>
        </div>
        <Button icon={<ReloadOutlined />} onClick={refreshCurrentView}>刷新数据</Button>
      </div>

      {!isAdmin && (
        <>
          <Row gutter={[16, 16]} style={{ marginBottom: 24 }}>
            <Col xs={24} sm={12} xl={6}><Card><Statistic title="当前积分" value={dashboard.points} prefix={<GiftOutlined />} /></Card></Col>
            <Col xs={24} sm={12} xl={6}><Card><Statistic title="待学习任务" value={dashboard.pending.length} prefix={<ClockCircleOutlined />} /></Card></Col>
            <Col xs={24} sm={12} xl={6}><Card><Statistic title="已超期任务" value={dashboard.overdue.length} prefix={<AuditOutlined />} /></Card></Col>
            <Col xs={24} sm={12} xl={6}><Card><Statistic title="累计超期扣分" value={learningSummary.totalDeducted} prefix={<CheckCircleOutlined />} /></Card></Col>
          </Row>
          {learningSummary.totalOverdueDays > 0 && (
            <Alert
              style={{ marginBottom: 24 }}
              type="warning"
              showIcon
              message="存在超期学习任务"
              description={`当前累计超期 ${learningSummary.totalOverdueDays} 天，完成学习后将停止继续扣分。`}
            />
          )}
        </>
      )}

      <Card bordered={false}>
        <Tabs items={isAdmin ? adminTabs : employeeTabs} size="large" />
      </Card>

      <Modal
        title={activeAssignment ? `资料答题：${activeAssignment.title}` : '资料答题'}
        open={questionModalOpen}
        onCancel={() => setQuestionModalOpen(false)}
        onOk={handleSubmitQuestionAnswers}
        okText="完成学习"
        width={isMobile ? '96%' : 760}
        confirmLoading={questionLoading}
        okButtonProps={{
          disabled:
            questions.length === 0 ||
            questions.some(question => !questionAnswers[question.id]) ||
            questions.some(question => {
              const feedback = questionFeedback[question.id];
              return feedback ? !feedback.is_correct : questionAnswers[question.id] !== question.answer;
            }),
        }}
      >
        {questions.length > 0 ? (
          <Space direction="vertical" size={18} style={{ width: '100%' }}>
            <Alert showIcon type="info" message="本资料需全部答对才算完成学习，选择答案后会立即显示正确答案与解析" />
            {questions.map((question, index) => (
              <Card key={question.id} type="inner" title={`第 ${index + 1} 题`}>
                <Space direction="vertical" style={{ width: '100%' }}>
                  <Text strong>{question.content}</Text>
                  <Radio.Group
                    value={questionAnswers[question.id]}
                    onChange={(e) => {
                      const selectedAnswer = e.target.value as string;
                      setQuestionAnswers(prev => ({ ...prev, [question.id]: selectedAnswer }));
                      setQuestionFeedback(prev => ({
                        ...prev,
                        [question.id]: {
                          question_id: question.id,
                          user_answer: selectedAnswer,
                          correct_answer: question.answer || '',
                          is_correct: selectedAnswer === question.answer,
                          explanation: question.explanation,
                        },
                      }));
                    }}
                  >
                    <Space direction="vertical">
                      {question.options.map(option => (
                        <Radio key={option} value={option}>{option}</Radio>
                      ))}
                    </Space>
                  </Radio.Group>
                  {questionFeedback[question.id] && (
                    <Alert
                      showIcon
                      type={questionFeedback[question.id].is_correct ? 'success' : 'error'}
                      message={
                        questionFeedback[question.id].is_correct
                          ? '回答正确'
                          : `回答错误，正确答案：${questionFeedback[question.id].correct_answer}`
                      }
                      description={questionFeedback[question.id].explanation || undefined}
                    />
                  )}
                </Space>
              </Card>
            ))}
          </Space>
        ) : <Empty description={questionLoading ? '正在加载试题...' : '暂无试题'} />}
      </Modal>

      <Modal
        title="模拟考试"
        open={mockExamOpen}
        onCancel={() => setMockExamOpen(false)}
        onOk={handleSubmitMockExam}
        okText="提交试卷"
        width={isMobile ? '96%' : 820}
      >
        <Space direction="vertical" size={18} style={{ width: '100%' }}>
          <Alert showIcon type="info" message="系统会根据当前题库自动组卷并即时判分" />
          {mockExamQuestions.map((question, index) => (
            <Card key={question.id} type="inner" title={`第 ${index + 1} 题`}>
              <Space direction="vertical" style={{ width: '100%' }}>
                <Text strong>{question.content}</Text>
                {question.type === 'multiple' ? (
                  <Checkbox.Group
                    options={question.options}
                    value={Array.isArray(mockExamAnswers[question.id]) ? mockExamAnswers[question.id] as string[] : []}
                    onChange={(value) => setMockExamAnswers(prev => ({ ...prev, [question.id]: value as string[] }))}
                  />
                ) : (
                  <Radio.Group
                    value={typeof mockExamAnswers[question.id] === 'string' ? mockExamAnswers[question.id] : undefined}
                    onChange={(e) => setMockExamAnswers(prev => ({ ...prev, [question.id]: e.target.value }))}
                  >
                    <Space direction="vertical">
                      {question.options.map(option => (
                        <Radio key={option} value={option}>{option}</Radio>
                      ))}
                    </Space>
                  </Radio.Group>
                )}
              </Space>
            </Card>
          ))}
        </Space>
      </Modal>

      <Modal
        title="管理考试课件与题库"
        open={manageExamModalOpen}
        onCancel={() => setManageExamModalOpen(false)}
        footer={null}
        width={isMobile ? '96%' : 960}
      >
        <Space direction="vertical" size={16} style={{ width: '100%' }}>
          <Alert showIcon type="info" message="视频课件按课时学习，文档资料会进入题库用于模拟考试。" />
          <Card title="上传考试课件/题库资料" loading={loading}>
            <Form
              form={examMaterialForm}
              layout="vertical"
              onFinish={handleUploadExamMaterial}
              initialValues={{ content_type: 'video', lesson_count: 1, duration_minutes: 0 }}
            >
              <Row gutter={16}>
                <Col xs={24} md={12}>
                  <Form.Item name="title" label="资料标题" rules={[{ required: true, message: '请输入标题' }]}>
                    <Input />
                  </Form.Item>
                </Col>
                <Col xs={24} md={12}>
                  <Form.Item name="content_type" label="资料类型" rules={[{ required: true }]}>
                    <Select options={[{ value: 'video', label: '视频课件' }, { value: 'document', label: '题库文档' }]} />
                  </Form.Item>
                </Col>
                <Col xs={24}>
                  <Form.Item name="description" label="资料说明">
                    <TextArea rows={2} />
                  </Form.Item>
                </Col>
                <Col xs={24} md={12}><Form.Item name="lesson_count" label="课时数"><InputNumber min={1} max={999} style={{ width: '100%' }} /></Form.Item></Col>
                <Col xs={24} md={12}><Form.Item name="duration_minutes" label="总时长（分钟）"><InputNumber min={0} max={10000} style={{ width: '100%' }} /></Form.Item></Col>
                <Col xs={24}>
                  <Form.Item label="上传文件" required>
                    <Upload beforeUpload={() => false} maxCount={1} fileList={examUploadList} onChange={({ fileList }) => setExamUploadList(fileList)}>
                      <Button icon={<UploadOutlined />}>选择考试课件文件</Button>
                    </Upload>
                  </Form.Item>
                </Col>
              </Row>
              <Button type="primary" htmlType="submit" loading={loading}>上传课件</Button>
            </Form>
          </Card>

          <Card title="当前考试课件与题库">
            <Table
              rowKey="id"
              dataSource={examMaterials}
              pagination={{ pageSize: 6 }}
              columns={[
                { title: '标题', dataIndex: 'title' },
                { title: '类型', dataIndex: 'content_type', render: (value: ContentType) => value === 'document' ? '题库文档' : '视频课件' },
                { title: '课时', dataIndex: 'lesson_count' },
                { title: '题目数', dataIndex: 'question_count', render: (value?: number) => value ?? 0 },
                {
                  title: '操作',
                  render: (_: unknown, record: TrainingMaterialItem) => (
                    <Button onClick={() => openTrainingMaterial(record.id, record.file_name)}>查看文件</Button>
                  ),
                },
              ]}
            />
          </Card>
        </Space>
      </Modal>
    </div>
  );
};

export default TrainingSystem;
