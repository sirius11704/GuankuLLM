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
