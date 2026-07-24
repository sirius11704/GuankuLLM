export interface Project {
  id: number;
  name: string;
  location: string;
  industry_type: string;
  status: string;
  start_date?: string;
  end_date?: string;
  manager_name: string;
  manager_id?: number;
  
  // Extended Fields
  project_type?: string;
  overview?: string;
  country_code?: string;
  construction_unit_name?: string;
  construction_unit_credit_code?: string;
  construction_unit_type?: string;
  construction_unit_address?: string;
  construction_unit_manager?: string;
  construction_unit_manager_contact?: string;
  approval_department?: string;
  approval_file_path?: string;
  investment_scale?: number;
  investment_source?: string;
  contract_amount?: number;
  fund_approval_file_path?: string;
  planning_permit_file_path?: string;
  construction_permit_file_path?: string;
  all_tasks_completed?: boolean;
}

export interface ProjectCreate {
  name: string;
  location: string;
  industry_type: string;
  manager_name: string;
  status?: string;
  start_date?: string;
  end_date?: string;
  manager_id?: number;
  
  // Extended Fields
  project_type?: string;
  country_code?: string;
  construction_unit_name?: string;
  construction_unit_credit_code?: string;
  construction_unit_type?: string;
  construction_unit_address?: string;
  construction_unit_manager?: string;
  construction_unit_manager_contact?: string;
  approval_department?: string;
  approval_file_path?: string;
  investment_scale?: number;
  investment_source?: string;
  contract_amount?: number;
  fund_approval_file_path?: string;
  planning_permit_file_path?: string;
  construction_permit_file_path?: string;
}

export interface ProjectUpdate extends Partial<ProjectCreate> {}

export interface ParticipatingUnit {
  id: number;
  project_id: number;
  name: string;
  service_content?: string;
  contact_person?: string;
  contact_info?: string;
  contract_file_path?: string;
}

export interface ParticipatingUnitCreate {
  name: string;
  service_content?: string;
  contact_person?: string;
  contact_info?: string;
  contract_file_path?: string;
}

export const UserRole = {
  ADMIN: "Administrator",
  COMPANY_LEADER: "Company Leader",
  PROJECT_MANAGER: "Project Manager",
  ENGINEER: "Professional Engineer"
} as const;

export type UserRole = typeof UserRole[keyof typeof UserRole];

export interface User {
  id: number;
  username: string;
  full_name: string;
  role: UserRole;
  email?: string;
  phone?: string;
  department?: string;
  is_active: boolean;
  permissions_json?: string;
  
  // Expert Profile
  title?: string;
  specialties?: string;
  certificates?: string;
  years_of_experience?: number;
}

export interface UserCreate {
  username: string;
  full_name: string;
  role: UserRole;
  password?: string;
  email?: string;
  phone?: string;
}

export interface Task {
  id: number;
  name: string;
  start_time?: string;
  end_time?: string;
  status: string;
  progress: number;
  assignee_id?: number;
  assignee_name?: string;
  reminder_user_id?: number;
  reminder_user_name?: string;
  project_id: number;
  parent_id?: number;
  
  // New Fields
  is_completed?: boolean;
  predecessor_ids?: string;
  actual_start_time?: string;
  actual_end_time?: string;
}

export interface WorkLog {
  id: number;
  project_id: number;
  user_id?: number;
  user_name: string;
  log_date: string;
  content: string;
  attachment_path?: string;
  score?: number;
  feedback?: string;
  suggestions?: string;
  
  // New Fields
  hours?: number;
  status?: string; // Submitted, Returned, Saved
  rejection_reason?: string;
}

export interface WorkLogCreate {
  project_id: number;
  user_name: string;
  log_date: string;
  content: string;
  hours?: number;
}

export interface DailyLogItem {
  id: number;
  log_type: 'department' | 'project';
  department?: string;
  project_id?: number;
  project_name?: string;
  user_id: number;
  user_name: string;
  log_date: string;
  content: string;
  source: string;
  updated_at: string;
  can_edit: boolean;
  can_delete: boolean;
}

export interface PersonnelPlanItem {
  id: number;
  project_id: number;
  role: string;
  responsibilities: string;
  count: number;
  assigned_users?: User[];
  actual_user_name?: string;
  actual_user_id?: number;
}

export interface ProjectWorkflow {
  id: number;
  project_id: number;
  mermaid_code: string;
  description: string;
}

export interface DailyReminder {
  task?: string;
  focus?: string;
  description?: string;
}

// ─── 日程类型 ───
export interface ScheduleItem {
  id: number;
  name: string;
  description?: string;
  project_id?: number;
  project_name?: string;
  schedule_date: string;
  scheduled_at?: string;
  type: 'normal' | 'project';
  creator_id?: number;
  creator_name?: string;
  source: string;
  created_at: string;
  updated_at: string;
}

export interface ScheduleCreate {
  name: string;
  description?: string;
  project_id?: number;
  schedule_date: string;
  scheduled_at?: string;
  type: string;
  source?: string;
}

// ─── Dashboard 真实数据 ───
export interface IndustryStat {
  name: string;
  count: number;
  contract_amount: number;
  contract_amount_str: string;
}

export interface SimpleStat {
  name: string;
  value: number;
  value_str?: string;
}

export interface MonthlyTrendItem {
  month: string;
  created: number;
  completed: number;
}

export interface RiskSummary {
  total_active: number;
  by_level: SimpleStat[];
}

export interface RealDashboardStats {
  project_count: number;
  status_counts: Record<string, number>;
  total_contract: number;
  total_contract_str: string;
  total_employees: number;
  total_agents: number;
  project_details: RealProjectItem[];
  today_schedules: ScheduleItem[];
  today: string;
  // New aggregated data
  industry_stats: IndustryStat[];
  project_type_stats: SimpleStat[];
  investment_stats: SimpleStat[];
  contract_field_stats: SimpleStat[];
  regional_stats: SimpleStat[];
  monthly_trend: MonthlyTrendItem[];
  risk_summary: RiskSummary;
}

export interface RealProjectItem {
  id: number;
  name: string;
  location: string;
  industry_type: string;
  status: string;
  status_key: 'planning' | 'in-progress' | 'completed';
  progress: number;
  employees: number;
  agents: number;
  contract_amount: number;
  contract_amount_str: string;
  manager_name: string;
  start_date?: string;
  end_date?: string;
}

// ─── 日志状态 ───
export interface LogBadgeStatus {
  has_written_today: boolean;
  pending_count: number;
  today: string;
}

// ─── Workspace 真实统计 ───
export interface WorkspaceStats {
  active_project_count: number;
  team_online: number;
  recent_activities: ActivityItem[];
  today: string;
}

export interface WbsTaskItem {
  id: number;
  name: string;
  project_id: number;
  project_name: string;
  start_time: string | null;
  end_time: string | null;
  status: string;
  assignee_name: string;
  is_completed: boolean;
}

export interface WbsTasksResponse {
  tasks: WbsTaskItem[];
  total: number;
  today: string;
}

export interface ActivityItem {
  time: string;
  action: string;
  target: string;
  user: string;
  project: string;
  color: string;
}

// ─── 人员管理 ───
export interface PersonnelItem {
  id: number;
  name: string;
  age?: number;
  gender?: string;
  titles?: string;        // JSON array string
  qualifications?: string; // JSON array string
  department?: string;
  feishu_union_id?: string;
  system_user_id?: number;
  agent_key?: string;
  status?: string;
  created_at: string;
  updated_at: string;
}

export interface PersonnelCreate {
  name: string;
  age?: number;
  gender?: string;
  titles?: string;
  qualifications?: string;
  department?: string;
  feishu_union_id?: string;
  system_user_id?: number;
  agent_key?: string;
  status?: string;
}

export interface AchievementItem {
  id: number;
  personnel_id: number;
  project_name: string;
  industry?: string;
  overview?: string;
  responsibility?: string;
  system_project_id?: number;
  created_at: string;
}

// Cost Related Types
export interface CategoryIIFee {
  name: string;
  amount: number;
  formula: string;
  description?: string;
}

export interface CategoryIIFeeResult {
  project_id: number;
  total_investment: number;
  fees: CategoryIIFee[];
}

export interface InvestmentEstimationResult {
  project_id: number;
  estimated_total_investment: number;
  construction_area?: number;
  unit_cost?: number;
  calculation_basis: string;
  calculation_process: string;
}

export interface CostAnalysisReport {
  project_id: number;
  analysis_type: string;
  report_content: string;
}

// ─── Agent 运行状态 ───
export interface AgentStats {
  agents: AgentInfo[];
  category_summary: Record<string, AgentCategorySummary>;
  total_agents: number;
  active_agents: number;
  total_calls_today: number;
}

export interface AgentInfo {
  id: number;
  name: string;
  agent_key: string;
  role_description: string;
  bound_mcp: string;
  skills: string[];
  is_active: boolean;
  icon: string;
  color: string;
  category: string;
  category_label: string;
  load: number;
  calls_today: number;
  avg_response_ms: number;
  uptime_hours: number;
  created_at: string | null;
}

export interface AgentCategorySummary {
  label: string;
  count: number;
  active_count: number;
  total_calls: number;
  avg_load: number;
}
