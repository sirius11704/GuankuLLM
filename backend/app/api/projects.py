from typing import List, Dict, Any, Optional
import json
import re
import os
import shutil
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Body, File, UploadFile, Query
from sqlmodel import Session, select, SQLModel
from sqlalchemy.orm import selectinload
from datetime import datetime
from app.database import get_session
from app.models.project import (
    Project, ProjectCreate, ProjectRead, ProjectUpdate,
    Task, TaskCreate, TaskRead, TaskUpdate,
    WorkLog, WorkLogCreate, WorkLogRead,
    PersonnelPlanItem, PersonnelPlanItemRead, PersonnelPlanItemUpdate, PersonnelPlanItemCreate,
    ProjectWorkflow, ProjectWorkflowRead,
    ParticipatingUnit, ParticipatingUnitCreate, ParticipatingUnitRead
)
from app.models.user import User
from app.services.project_service import (
    generate_wbs_llm, 
    generate_personnel_plan, 
    generate_personnel_architecture_chart,
    generate_workflow_diagram, 
    generate_work_log_content,
    analyze_work_log,
    generate_daily_reminder,
    calculate_work_log_hours,
    generate_wbs_from_content
)
from app.services.document_parser import extract_text_from_file
from app.services.generated_file_service import GeneratedFileService
from app.services.project_assignment_service import (
    apply_default_reminder,
    assign_task_or_default_reminder,
    reconcile_project_task_assignments,
)

router = APIRouter()

from app.core.config import settings

UPLOAD_DIR = settings.UPLOADS_DIR
os.makedirs(UPLOAD_DIR, exist_ok=True)

from app.models.user import User, UserRole
from app.models.risk import RiskRecord
from app.models.knowledge import KnowledgeItem
from app.api import deps
from sqlalchemy import or_


def _build_guest_project_read(project: Project) -> ProjectRead:
    data = ProjectRead.from_orm(project)
    data.overview = "仅演示可见，详细信息已隐藏"
    data.client_requirements = None
    data.expected_achievements = None
    data.construction_content = None
    data.manager_name = None
    data.construction_unit_name = None
    data.location = None
    data.total_investment = None
    data.funding_source = None
    data.all_tasks_completed = False
    return data


def _require_project_detail_access(project: Optional[Project], current_user: User, session: Session) -> Project:
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    from app.services.authorization_service import can_read_project
    if can_read_project(project, current_user, session):
        return project

    raise HTTPException(status_code=403, detail="Not authorized to access this project")

# ... (imports)

@router.get("/unsubmitted-logs-check")
def check_unsubmitted_logs(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    """
    Check if current user has submitted a log for today.
    """
    if current_user.role == UserRole.ADMIN:
        return {"unsubmitted": []}

    today = datetime.now().date()
    
    # Let's find projects user is involved in.
    active_projects = []
    
    # Managed
    managed = session.exec(select(Project).where(Project.manager_id == current_user.id, Project.status != "Completed")).all()
    active_projects.extend(managed)
    
    # Assigned Tasks
    assigned_tasks = session.exec(select(Task).where(Task.assignee_id == current_user.id)).all()
    assigned_pids = {t.project_id for t in assigned_tasks if t.project_id is not None}
    
    # Assigned Projects (fetch)
    if assigned_pids:
        assigned_projs = session.exec(select(Project).where(Project.id.in_(assigned_pids), Project.status != "Completed")).all()
        active_projects.extend(assigned_projs)
        
    # Deduplicate
    unique_projects = {p.id: p for p in active_projects}
    
    unsubmitted_projects = []
    for pid, p in unique_projects.items():
        # Check if log exists for today
        log = session.exec(select(WorkLog).where(
            WorkLog.project_id == pid, 
            WorkLog.user_id == current_user.id,
            WorkLog.log_date == today
        )).first()
        
        # Also check if log is Returned
        if not log:
            unsubmitted_projects.append({
                "id": pid, 
                "name": p.name,
                "status": "Unsubmitted",
                "rejection_reason": None,
                "content": None
            })
        elif log.status == "Returned":
            unsubmitted_projects.append({
                "id": pid, 
                "name": p.name,
                "status": "Returned",
                "rejection_reason": log.rejection_reason,
                "content": log.content
            })
            
    return {"unsubmitted": unsubmitted_projects}



@router.post("/", response_model=ProjectRead)
def create_project(project: ProjectCreate, current_user: User = Depends(deps.get_current_admin_user), session: Session = Depends(get_session)):
    try:
        mgr_name = (project.manager_name or "").strip()
        if mgr_name and not project.manager_id:
            matched_user = session.exec(select(User).where(User.full_name == mgr_name)).first()
            if not matched_user:
                from app.models.personnel import Personnel
                matched_pers = session.exec(select(Personnel).where(Personnel.name == mgr_name)).first()
                if matched_pers and matched_pers.system_user_id:
                    matched_user = session.get(User, matched_pers.system_user_id)
            if matched_user:
                project.manager_id = matched_user.id

        db_project = Project.from_orm(project)
        session.add(db_project)
        session.commit()
        session.refresh(db_project)
        return db_project
    except Exception as e:
        session.rollback()
        print(f"Create project error: {e}", flush=True)
        raise HTTPException(status_code=500, detail=f"创建项目失败: {str(e)}")

@router.get("/", response_model=List[ProjectRead])
def read_projects(
    offset: int = 0,
    limit: int = 100,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    try:
        query = select(Project)

        if current_user.role == UserRole.GUEST:
            return []

        if current_user.role not in (UserRole.ADMIN, UserRole.COMPANY_LEADER):
            from app.services.authorization_service import can_read_project
            visible_ids = [p.id for p in session.exec(select(Project)).all() if can_read_project(p, current_user, session)]
            if not visible_ids:
                return []
            query = query.where(Project.id.in_(visible_ids))

        query = query.options(selectinload(Project.tasks))
        projects = session.exec(query.offset(offset).limit(limit)).all()

        results = []
        for p in projects:
            try:
                p_read = ProjectRead.from_orm(p)
                try:
                    tasks = p.tasks
                    if tasks is None:
                        p_read.all_tasks_completed = False
                    else:
                        p_read.all_tasks_completed = all((t.status == "Completed" or t.is_completed) for t in tasks) if tasks else False
                except Exception as task_error:
                    print(f"Error checking tasks for project {p.id}: {task_error}", flush=True)
                    p_read.all_tasks_completed = False
                results.append(p_read)
            except Exception as e:
                print(f"Error processing project {p.id}: {e}", flush=True)
                continue

        return results
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"Critical Error in read_projects: {e}", flush=True)
        return []

@router.get("/{project_id}", response_model=ProjectRead)
def read_project(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    return project

@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(
    project_id: int,
    project_update: ProjectUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    db_project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    from app.services.authorization_service import can_write_project
    if not can_write_project(db_project, current_user):
        raise HTTPException(status_code=403, detail="Only the assigned project manager may modify this project")
    
    project_data = project_update.dict(exclude_unset=True)
    if "manager_id" in project_data and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Only administrators may change the project manager")
    for key, value in project_data.items():
        setattr(db_project, key, value)
        
    session.add(db_project)
    session.commit()
    session.refresh(db_project)
    return db_project

@router.delete("/{project_id}")
def delete_project(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_admin_user)
):
    db_project = session.get(Project, project_id)
    if not db_project:
        raise HTTPException(status_code=404, detail="Project not found")

    try:
        from app.models.evaluation import PostEvaluation
        from app.models.project import Task, WorkLog, PersonnelPlanItem, ParticipatingUnit, ProjectWorkflow
        from app.models.contract import Contract

        post_evaluations = session.exec(select(PostEvaluation).where(PostEvaluation.project_id == project_id)).all()
        for item in post_evaluations:
            session.delete(item)

        risks = session.exec(select(RiskRecord).where(RiskRecord.project_id == project_id)).all()
        for item in risks:
            session.delete(item)

        tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
        for item in tasks:
            session.delete(item)

        worklogs = session.exec(select(WorkLog).where(WorkLog.project_id == project_id)).all()
        for item in worklogs:
            session.delete(item)

        personnel_items = session.exec(select(PersonnelPlanItem).where(PersonnelPlanItem.project_id == project_id)).all()
        for item in personnel_items:
            session.delete(item)

        participating_units = session.exec(select(ParticipatingUnit).where(ParticipatingUnit.project_id == project_id)).all()
        for item in participating_units:
            session.delete(item)

        workflows = session.exec(select(ProjectWorkflow).where(ProjectWorkflow.project_id == project_id)).all()
        for item in workflows:
            session.delete(item)

        contracts = session.exec(select(Contract).where(Contract.project_id == project_id)).all()
        for item in contracts:
            session.delete(item)

        session.delete(db_project)
        session.commit()
        return {"ok": True}
    except Exception as e:
        session.rollback()
        print(f"Delete project error: {e}", flush=True)
        raise HTTPException(status_code=500, detail=f"删除项目失败: {str(e)}")

# --- Tasks (WBS) ---

@router.post("/{project_id}/tasks", response_model=TaskRead)
def create_task_for_project(
    project_id: int,
    task: TaskCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    
    db_task = Task.from_orm(task)
    db_task.project_id = project_id
    try:
        assign_task_or_default_reminder(session, db_task, project, task.assignee_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    session.add(db_task)
    session.commit()
    session.refresh(db_task)
    return db_task

@router.get("/{project_id}/tasks", response_model=List[TaskRead])
def read_tasks(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    _require_project_detail_access(session.get(Project, project_id), current_user, session)
    tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
    return tasks



class ScheduleAnalysisRequest(SQLModel):
    baseline: List[Dict[str, Any]]
    adjustments: List[Dict[str, Any]]
    simulated_schedule: List[Dict[str, Any]]

@router.post("/{project_id}/analyze-schedule")
def analyze_schedule_impact(
    project_id: int,
    request: ScheduleAnalysisRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    """
    Analyze schedule adjustment impact using AI.
    payload structure:
    {
        "baseline": [...],
        "adjustments": [...], // List of changes with impact description
        "simulated_schedule": [...]
    }
    """
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)

    payload = request.dict()
    adjustments = payload.get("adjustments", [])
    
    # Format adjustments for AI
    adjustments_text = "【本次模拟调整内容】\n"
    if not adjustments:
        adjustments_text += "无明显调整。\n"
    else:
        for adj in adjustments:
            adjustments_text += f"- 任务【{adj.get('name')}】: {adj.get('impact')}\n"
            adjustments_text += f"  原计划: {adj.get('originalStart')} 至 {adj.get('originalEnd')}\n"
            adjustments_text += f"  调整后: {adj.get('newStart')} 至 {adj.get('newEnd')}\n"

    system_prompt = "你是一名资深的工程项目进度管理专家，擅长进行进度偏差分析和风险预控。"
    
    prompt = f"""
    项目名称：{project.name}
    项目概况：{project.overview or '暂无'}
    
    用户正在使用进度模拟工具调整计划。以下是本次调整的具体情况及其对单个任务的影响：
    
    {adjustments_text}
    
    【任务】
    请重点分析这些**具体的调整**对项目整体进度的影响：
    1. **偏差分析**：上述调整的任务（特别是延误的任务）是否属于关键路径？对总工期有何潜在影响？
    2. **连带影响**：这些调整是否会引发后续任务的连锁反应？
    3. **管理建议**：
       - 如果出现延误，为了确保项目按期完工，建议采取哪些具体的赶工措施（如增加资源、并行施工、技术优化等）？
       - 如果进度提前，为了确保项目质量，应该注意哪些事项？
    
    请输出一段简练、专业的分析建议，重点针对本次调整的内容提出对策。
    """
    
    from app.services.project_service import call_llm_text
    analysis = call_llm_text(
        prompt,
        system_prompt,
        current_user=current_user,
        session=session,
        usage_description="进度模拟分析建议",
        lobster_agent="project_planner",
    )
    
    return {"analysis": analysis}

# --- Work Log Endpoints ---

@router.post("/{project_id}/work-logs/{log_id}/return")
def return_work_log(project_id: int, log_id: int, reason: str = Body(..., embed=True), session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    """
    Return a work log to the engineer (Status: Returned).
    """
    log = session.get(WorkLog, log_id)
    if not log or log.project_id != project_id:
        raise HTTPException(status_code=404, detail="Work log not found")
        
    # Permission check: Only PM or Admin can return logs
    project = session.get(Project, project_id)
    if current_user.role != UserRole.ADMIN and (current_user.role != UserRole.PROJECT_MANAGER or project.manager_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to return logs")
        
    log.status = "Returned"
    log.rejection_reason = reason
    session.add(log)
    session.commit()
    return {"ok": True}

from pydantic import BaseModel

class SaveLogRequest(BaseModel):
    hours: Optional[float] = None
    remarks: Optional[str] = None

@router.post("/{project_id}/work-logs/{log_id}/save")
def save_work_log(project_id: int, log_id: int, payload: SaveLogRequest = None, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    """
    Save/Approve a work log (Status: Saved).
    """
    log = session.get(WorkLog, log_id)
    if not log or log.project_id != project_id:
        raise HTTPException(status_code=404, detail="Work log not found")
        
    # Permission check
    project = session.get(Project, project_id)
    if current_user.role != UserRole.ADMIN and (current_user.role != UserRole.PROJECT_MANAGER or project.manager_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to save logs")
        
    if payload:
        if payload.hours is not None:
            log.hours = payload.hours
        if payload.remarks is not None:
            log.pm_approval_remarks = payload.remarks
            
    log.status = "Saved"
    log.rejection_reason = None # Clear rejection reason if any
    session.add(log)
    session.commit()
    
    # Trigger Team Analysis regeneration since a log has been approved
    from fastapi import BackgroundTasks
    # Since we don't have BackgroundTasks injected here directly, we'll just run it synchronously
    # It takes a few seconds but ensures the analysis is ready.
    try:
        generate_team_analysis(project, session)
    except Exception as e:
        print(f"Failed to generate team analysis: {e}")
        
    return {"ok": True}

@router.get("/{project_id}/saved-logs", response_model=List[WorkLogRead])
def get_saved_logs(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    """
    Get all saved (archived) logs for a project.
    """
    _require_project_detail_access(session.get(Project, project_id), current_user, session)
    logs = session.exec(select(WorkLog).where(WorkLog.project_id == project_id, WorkLog.status == "Saved").order_by(WorkLog.log_date.desc())).all()
    return logs

@router.get("/{project_id}/team-log-status")
def get_team_log_status(project_id: int, date: str = Query(None), session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    """
    Get submission status for all team members (Engineers) in the project.
    """
    project = session.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    # Permission check
    if current_user.role != UserRole.ADMIN and (current_user.role != UserRole.PROJECT_MANAGER or project.manager_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized")

    if date:
        target_date = datetime.strptime(date, "%Y-%m-%d").date()
    else:
        target_date = datetime.now().date()

    # 1. Identify Team Members
    # Logic: Users who have tasks in this project OR are in personnel plan?
    # For simplicity, let's look at all users who have EVER been assigned a task in this project,
    # OR users with Role=Engineer (if we want to be broader). 
    # Better: Users with "Engineer" role who are assigned to at least one task in this project.
    
    # Get all engineers
    # engineers = session.exec(select(User).where(User.role == UserRole.ENGINEER)).all()
    
    # Get users with tasks in this project
    tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
    involved_user_ids = {t.assignee_id for t in tasks if t.assignee_id}
    
    # Fetch user details
    if involved_user_ids:
        team_members = session.exec(select(User).where(User.id.in_(involved_user_ids))).all()
    else:
        team_members = []
        
    # 2. Check logs for target date
    logs = session.exec(select(WorkLog).where(
        WorkLog.project_id == project_id, 
        WorkLog.log_date == target_date
    )).all()
    
    # Map user_id to list of logs
    user_log_map = {}
    for log in logs:
        if log.user_id not in user_log_map:
            user_log_map[log.user_id] = []
        user_log_map[log.user_id].append(log)
    
    result = []
    for member in team_members:
        # Skip if member is the PM or Admin themselves (unless they submit logs too?)
        # Usually engineers submit logs.
        if member.id == current_user.id: 
             continue 

        member_logs = user_log_map.get(member.id, [])
        
        status = "Unsubmitted"
        if member_logs:
            # Use the status of the first log (assuming one log per day per user)
            # Or determine based on priority: Returned > Submitted > Saved?
            # Actually, if it's Returned, we want to see "Returned".
            # If there are multiple (which shouldn't happen), checking the last one is safe.
            last_log = member_logs[-1]
            status = last_log.status
            
        result.append({
            "user_id": member.id,
            "user_name": member.full_name or member.username,
            "status": status,
            "logs": member_logs # Return list of logs
        })
        
    return result

@router.get("/{project_id}/team-analysis")
def get_team_log_analysis(project_id: int, session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    """
    Get AI analysis for today's team work logs. Returns cached analysis if available.
    """
    # Permission check
    project = session.get(Project, project_id)
    if current_user.role != UserRole.ADMIN and (current_user.role != UserRole.PROJECT_MANAGER or project.manager_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized")

    today = datetime.now().date()
    
    # Check cache first
    if project.team_analysis_date == today and project.team_analysis_cache:
        return {"analysis": project.team_analysis_cache}
        
    # If no cache, return empty or generic message (do not generate on read)
    return {"analysis": "暂无今日最新的团队分析报告。团队分析将在项目经理审核日志后自动生成。"}

def generate_team_analysis(project: Project, session: Session):
    """Internal function to generate team analysis and save to cache."""
    today = datetime.now().date()
    logs = session.exec(select(WorkLog).where(WorkLog.project_id == project.id, WorkLog.log_date == today)).all()
    
    if not logs:
        project.team_analysis_cache = "今日暂无团队日志提交。"
        project.team_analysis_date = today
        session.add(project)
        session.commit()
        return
        
    # Construct prompt
    log_texts = ""
    for log in logs:
        log_texts += f"- {log.user_name} ({log.hours}h): {log.content} (评分: {log.score})\n"
        
    prompt = f"""
    项目：{project.name}
    今日团队日志汇总：
    {log_texts}
    
    请根据以上日志进行简要的团队工作情况分析：
    1. 整体进度与状态
    2. 是否有异常或由于工时不足/效率低导致的问题
    3. 针对项目经理的改进建议
    
    请输出一段100-200字的分析。
    """
    
    system_prompt = "你是一名资深项目经理助手，擅长分析团队日报。"
    from app.services.project_service import call_llm_text
    analysis = call_llm_text(
        prompt,
        system_prompt,
        current_user=None,
        session=session,
        usage_description="团队日志分析",
        lobster_agent="log_manager",
    )
    
    project.team_analysis_cache = analysis
    project.team_analysis_date = today
    session.add(project)
    session.commit()

# Removed unsubmitted-logs-check from here as it was moved to top to avoid path conflict
# @router.get("/unsubmitted-logs-check")
# def check_unsubmitted_logs...

@router.post("/{project_id}/generate-wbs", response_model=List[TaskRead])
def generate_wbs(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    
    existing_tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
    if existing_tasks:
        return existing_tasks

    start_date = datetime.combine(project.start_date, datetime.min.time()) if project.start_date else datetime.now()
    end_date = datetime.combine(project.end_date, datetime.min.time()) if project.end_date else None
    
    templates = generate_wbs_llm(
        project_name=project.name,
        industry_type=project.industry_type,
        start_date=start_date,
        end_date=end_date,
        overview=project.overview or "",
        project_type=project.project_type or ""
    )

    # 自动保存 WBS 分解表
    try:
        GeneratedFileService.auto_save(
            user_id=current_user.id if current_user else 1,
            title=f"{project.name} WBS工作分解表",
            content_text=json.dumps(templates, ensure_ascii=False, indent=2),
            source_module="wbs",
        )
    except Exception:
        pass

    created_tasks = []
    id_map = {} # Map temp_id (int) to real DB id (int)
    pending_predecessors = [] # List of (db_task, temp_predecessors_list)

    for t_dict in templates:
        # Extract temp fields
        temp_id = t_dict.pop("temp_id", None)
        temp_preds = t_dict.pop("temp_predecessors", [])
        
        # Create Task
        db_task = Task(project_id=project_id, **t_dict)
        try:
            apply_default_reminder(session, db_task, project)
        except ValueError:
            # Imported/AI-generated WBS must never leave a non-staffed owner
            # behind.  A missing or invalid owner is safely routed to the PM.
            assign_task_or_default_reminder(session, db_task, project, None)
        session.add(db_task)
        session.commit()
        session.refresh(db_task)
        
        created_tasks.append(db_task)
        if temp_id:
            id_map[temp_id] = db_task.id
        
        if temp_preds:
            pending_predecessors.append((db_task, temp_preds))
            
    # Second pass: Update predecessors
    for db_task, preds in pending_predecessors:
        real_pred_ids = []
        for p in preds:
            if p in id_map:
                real_pred_ids.append(str(id_map[p]))
        
        if real_pred_ids:
            db_task.predecessor_ids = ",".join(real_pred_ids)
            session.add(db_task)
            
    session.commit()
    return created_tasks

@router.post("/{project_id}/upload-wbs", response_model=List[TaskRead])
def upload_wbs_file(
    project_id: int, 
    file: UploadFile = File(...), 
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
        
    # Save file temporarily
    file_ext = os.path.splitext(file.filename)[1]
    file_name = f"wbs_upload_{project_id}_{int(datetime.now().timestamp())}{file_ext}"
    file_path = os.path.join(UPLOAD_DIR, file_name)
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # Extract text
        content = extract_text_from_file(file_path)
        if not content:
            raise HTTPException(status_code=400, detail="Could not extract text from file")
            
        start_date = datetime.combine(project.start_date, datetime.min.time()) if project.start_date else datetime.now()
        
        # Generate tasks from content
        templates = generate_wbs_from_content(
            project_name=project.name,
            file_content=content,
            start_date=start_date
        )
        
        created_tasks = []
        id_map = {} 
        pending_predecessors = [] 

        for t_dict in templates:
            temp_id = t_dict.pop("temp_id", None)
            temp_preds = t_dict.pop("temp_predecessors", [])
            
            db_task = Task(project_id=project_id, **t_dict)
            try:
                apply_default_reminder(session, db_task, project)
            except ValueError:
                assign_task_or_default_reminder(session, db_task, project, None)
            session.add(db_task)
            session.commit()
            session.refresh(db_task)
            
            created_tasks.append(db_task)
            if temp_id:
                id_map[temp_id] = db_task.id
            
            if temp_preds:
                pending_predecessors.append((db_task, temp_preds))
                
        for db_task, preds in pending_predecessors:
            real_pred_ids = []
            for p in preds:
                if p in id_map:
                    real_pred_ids.append(str(id_map[p]))
            
            if real_pred_ids:
                db_task.predecessor_ids = ",".join(real_pred_ids)
                session.add(db_task)
                
        session.commit()
        return created_tasks
        
    finally:
        # Cleanup temp file? Maybe keep it for record? User didn't ask to keep. 
        # But for debugging let's keep it in uploads/wbs if we want.
        # Current UPLOAD_DIR is "uploads".
        pass

# --- Personnel Plan ---

@router.post("/{project_id}/generate-personnel", response_model=List[PersonnelPlanItemRead])
def generate_personnel(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    
    # Delete existing plan if requested? User said "re-generate".
    # Let's delete existing plan first to allow regeneration.
    existing_plan = session.exec(select(PersonnelPlanItem).where(PersonnelPlanItem.project_id == project_id)).all()
    for item in existing_plan:
        session.delete(item)
    session.commit() # Commit deletion

    tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
    tasks_summary = ""
    if tasks:
        tasks_summary = "\n".join([f"- {t.name} (Time: {t.start_time} to {t.end_time})" for t in tasks])

    plan_data = generate_personnel_plan(project.name, project.industry_type, tasks_summary)
    
    created_items = []
    for item in plan_data:
        count_val = 1
        raw_count = item.get("count", 1)
        if isinstance(raw_count, int):
            count_val = raw_count
        elif isinstance(raw_count, str):
            match = re.search(r'\d+', raw_count)
            if match:
                count_val = int(match.group())
        
        db_item = PersonnelPlanItem(
            project_id=project_id,
            role=item["role"],
            responsibilities=item["responsibilities"],
            count=count_val
        )
        session.add(db_item)
        created_items.append(db_item)
    
    session.commit()
    for item in created_items:
        session.refresh(item)
        
    return created_items

@router.get("/{project_id}/personnel", response_model=List[PersonnelPlanItemRead])
def read_personnel(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    _require_project_detail_access(session.get(Project, project_id), current_user, session)
    plan = session.exec(select(PersonnelPlanItem).options(selectinload(PersonnelPlanItem.assigned_users)).where(PersonnelPlanItem.project_id == project_id)).all()
    return plan

@router.post("/{project_id}/personnel-items", response_model=PersonnelPlanItemRead)
def create_personnel_item(
    project_id: int,
    item: PersonnelPlanItemCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
        
    db_item = PersonnelPlanItem.from_orm(item)
    db_item.project_id = project_id
    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    return db_item

@router.delete("/personnel/{item_id}")
def delete_personnel_item(
    item_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    item = session.get(PersonnelPlanItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Personnel item not found")
    project = _require_project_detail_access(session.get(Project, item.project_id), current_user, session)
    session.delete(item)
    session.commit()
    if reconcile_project_task_assignments(session, project):
        session.commit()
    return {"ok": True}

@router.patch("/personnel/{item_id}", response_model=PersonnelPlanItemRead)
def update_personnel_item(
    item_id: int,
    item_update: PersonnelPlanItemUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    db_item = session.get(PersonnelPlanItem, item_id)
    if not db_item:
        raise HTTPException(status_code=404, detail="Personnel item not found")
    _require_project_detail_access(session.get(Project, db_item.project_id), current_user, session)
        
    update_data = item_update.dict(exclude_unset=True)

    if "assigned_user_ids" in update_data:
        user_ids = update_data.pop("assigned_user_ids")
        db_item.assigned_users = []
        if user_ids:
            users = session.exec(select(User).where(User.id.in_(user_ids))).all()
            db_item.assigned_users = users
            # Update legacy display field
            db_item.actual_user_name = ", ".join([u.full_name for u in users])
        else:
            db_item.actual_user_name = None

    if "actual_user_id" in update_data:
        user_id = update_data["actual_user_id"]
        if user_id:
            user = session.get(User, user_id)
            if user:
                db_item.actual_user_name = user.full_name
            else:
                db_item.actual_user_name = None
        else:
            db_item.actual_user_name = None

    for key, value in update_data.items():
        setattr(db_item, key, value)
        
    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    project = session.get(Project, db_item.project_id)
    if project and reconcile_project_task_assignments(session, project):
        session.commit()
    # Re-query to ensure relationship is loaded for response
    db_item = session.exec(select(PersonnelPlanItem).options(selectinload(PersonnelPlanItem.assigned_users)).where(PersonnelPlanItem.id == item_id)).one()
    return db_item

@router.post("/{project_id}/work-logs", response_model=WorkLogRead)
def create_work_log(project_id: int, log: WorkLogCreate, session: Session = Depends(get_session), current_user: User = Depends(deps.forbid_guest)):
    """
    Create work log for a project.
    Prevents duplicate submission for same user, project, and date.
    """
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)

    # Check for duplicate log
    existing_log = session.exec(select(WorkLog).where(
        WorkLog.project_id == project_id,
        WorkLog.user_id == current_user.id,
        WorkLog.log_date == log.log_date
    )).first()

    if existing_log:
        if existing_log.status == "Returned":
            # Allow update
            update_data = log.dict(exclude_unset=True)
            for key, value in update_data.items():
                setattr(existing_log, key, value)
            
            existing_log.status = "Submitted" # Reset to submitted
            existing_log.rejection_reason = None # Clear rejection
            
            # Context for analysis
            user_role_info = f"{current_user.title or '工程师'} ({current_user.specialties or '未指定专业'})"
            
            tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
            tasks_summary = "\n".join([f"- {t.name} (Status: {t.status})" for t in tasks])
            
            risks = session.exec(select(RiskRecord).where(RiskRecord.project_id == project_id, RiskRecord.status == "Active")).all()
            risks_summary = "\n".join([f"- [{r.level}] {r.description}" for r in risks]) if risks else "暂无记录"
            
            docs = session.exec(select(KnowledgeItem).where(KnowledgeItem.project_id == project_id)).all()
            docs_summary = "\n".join([f"- {d.title}: {d.content_summary or '无摘要'}" for d in docs]) if docs else "暂无记录"

            analysis = analyze_work_log(
                project_name=project.name, 
                log_content=existing_log.content, 
                relevant_tasks=tasks_summary,
                user_role_info=user_role_info,
                risks_summary=risks_summary,
                docs_summary=docs_summary
            )
            if analysis:
                existing_log.score = analysis.get("score")
                existing_log.feedback = analysis.get("feedback")
                existing_log.suggestions = analysis.get("suggestions")
                existing_log.ai_suggested_hours = analysis.get("suggested_hours")

            session.add(existing_log)
            session.commit()
            session.refresh(existing_log)
            return existing_log
        else:
            raise HTTPException(status_code=400, detail="今日日志已提交，请勿重复提交。如需修改请联系管理员退回。")
    
    db_log = WorkLog.from_orm(log)
    db_log.project_id = project_id
    db_log.user_id = current_user.id # Ensure user_id is set from token
    
    # Context for analysis
    user_role_info = f"{current_user.title or '工程师'} ({current_user.specialties or '未指定专业'})"
    
    tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
    tasks_summary = "\n".join([f"- {t.name} (Status: {t.status})" for t in tasks])
    
    risks = session.exec(select(RiskRecord).where(RiskRecord.project_id == project_id, RiskRecord.status == "Active")).all()
    risks_summary = "\n".join([f"- [{r.level}] {r.description}" for r in risks]) if risks else "暂无记录"
    
    docs = session.exec(select(KnowledgeItem).where(KnowledgeItem.project_id == project_id)).all()
    docs_summary = "\n".join([f"- {d.title}: {d.content_summary or '无摘要'}" for d in docs]) if docs else "暂无记录"

    analysis = analyze_work_log(
        project_name=project.name, 
        log_content=db_log.content, 
        relevant_tasks=tasks_summary,
        user_role_info=user_role_info,
        risks_summary=risks_summary,
        docs_summary=docs_summary
    )
    if analysis:
        db_log.score = analysis.get("score")
        db_log.feedback = analysis.get("feedback")
        db_log.suggestions = analysis.get("suggestions")
        db_log.ai_suggested_hours = analysis.get("suggested_hours")

    session.add(db_log)
    session.commit()
    session.refresh(db_log)
    return db_log

@router.post("/{project_id}/logs", response_model=WorkLogRead)
def create_project_log(
    project_id: int,
    log: WorkLogCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.forbid_guest)
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    
    db_log = WorkLog.from_orm(log)
    db_log.project_id = project_id
    session.add(db_log)
    session.commit()
    session.refresh(db_log)
    return db_log

@router.post("/{project_id}/generate-personnel-chart")
def generate_personnel_chart(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
        
    personnel = session.exec(select(PersonnelPlanItem).options(selectinload(PersonnelPlanItem.assigned_users)).where(PersonnelPlanItem.project_id == project_id)).all()
    if not personnel:
        raise HTTPException(status_code=400, detail="No personnel plan found")
        
    personnel_list = []
    for p in personnel:
        p_dict = p.dict()
        p_dict["assigned_users"] = [u.dict() for u in p.assigned_users]
        personnel_list.append(p_dict)
    
    chart_code = generate_personnel_architecture_chart(project.name, personnel_list)
    return {"mermaid_code": chart_code}

# --- Workflow ---

@router.post("/{project_id}/generate-workflow", response_model=ProjectWorkflowRead)
def generate_workflow(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    
    existing_workflow = session.exec(select(ProjectWorkflow).where(ProjectWorkflow.project_id == project_id)).first()
    if existing_workflow:
        session.delete(existing_workflow)
        session.commit()
    
    wf_data = generate_workflow_diagram(project.name, project.industry_type, project.overview or "")
    
    db_workflow = ProjectWorkflow(
        project_id=project_id,
        mermaid_code=wf_data["mermaid_code"],
        description=wf_data["description"]
    )
    session.add(db_workflow)
    session.commit()
    session.refresh(db_workflow)
    return db_workflow

@router.get("/{project_id}/workflow", response_model=ProjectWorkflowRead)
def read_workflow(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    _require_project_detail_access(session.get(Project, project_id), current_user, session)
    workflow = session.exec(select(ProjectWorkflow).where(ProjectWorkflow.project_id == project_id)).first()
    if not workflow:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return workflow

# --- Work Logs ---

@router.post("/{project_id}/generate-log-assist")
def generate_log_assist(
    project_id: int,
    payload: Dict[str, str] = Body(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.forbid_guest)
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    
    content = payload.get("content", "")
    return {"content": generate_work_log_content(project.name, content)}

@router.get("/{project_id}/work-logs", response_model=List[WorkLogRead])
def read_work_logs(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    _require_project_detail_access(session.get(Project, project_id), current_user, session)
    logs = session.exec(select(WorkLog).where(WorkLog.project_id == project_id)).all()
    return logs



@router.delete("/work-logs/{log_id}")
def delete_work_log(
    log_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    log = session.get(WorkLog, log_id)
    if not log:
        raise HTTPException(status_code=404, detail="Log not found")
    _require_project_detail_access(session.get(Project, log.project_id), current_user, session)
    session.delete(log)
    session.commit()
    return {"ok": True}

# --- Reminders ---

@router.get("/{project_id}/daily-reminders")
def get_daily_reminders(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    
    latest_log = session.exec(select(WorkLog).where(WorkLog.project_id == project_id).order_by(WorkLog.log_date.desc())).first()
    suggestions = latest_log.suggestions if latest_log else ""

    return generate_daily_reminder(project.name, project.status, suggestions)

# --- Participating Units ---

@router.post("/{project_id}/participating-units", response_model=ParticipatingUnitRead)
def create_participating_unit(
    project_id: int,
    unit: ParticipatingUnitCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER))
):
    project = _require_project_detail_access(session.get(Project, project_id), current_user, session)
    
    unit.project_id = project_id
    db_unit = ParticipatingUnit.from_orm(unit)
    session.add(db_unit)
    session.commit()
    session.refresh(db_unit)
    return db_unit

@router.get("/{project_id}/participating-units", response_model=List[ParticipatingUnitRead])
def read_participating_units(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    _require_project_detail_access(session.get(Project, project_id), current_user, session)
    units = session.exec(select(ParticipatingUnit).where(ParticipatingUnit.project_id == project_id)).all()
    return units

@router.delete("/participating-units/{unit_id}")
def delete_participating_unit(
    unit_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.require_roles(UserRole.ADMIN, UserRole.PROJECT_MANAGER)),
):
    unit = session.get(ParticipatingUnit, unit_id)
    if not unit:
        raise HTTPException(status_code=404, detail="Participating unit not found")
    _require_project_detail_access(session.get(Project, unit.project_id), current_user, session)
    session.delete(unit)
    session.commit()
    return {"ok": True}

# --- File Upload ---

@router.post("/upload")
def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(deps.get_current_user),
):
    filename = f"{uuid4()}_{file.filename}"
    file_path = os.path.join(UPLOAD_DIR, filename)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    return {"filename": file.filename, "path": f"/static/{filename}"}

@router.get("/{project_id}/progress-stats")
def get_progress_stats(
    project_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user)
):
    _require_project_detail_access(session.get(Project, project_id), current_user, session)
    tasks = session.exec(select(Task).where(Task.project_id == project_id)).all()
    
    total = len(tasks)
    completed = 0
    ahead = 0
    on_time = 0
    lagging = 0
    delayed_pending = 0
    now = datetime.now()

    for t in tasks:
        if t.status == 'Completed':
            completed += 1
            if t.actual_end_time and t.end_time:
                diff = (t.actual_end_time - t.end_time).total_seconds() / (24 * 3600)
                if diff > 3:
                    lagging += 1
                elif diff < 0:
                    ahead += 1
                else:
                    on_time += 1
            else:
                on_time += 1
        else:
            if t.end_time and t.end_time < now:
                delayed_pending += 1
            
    return {
        "total": total,
        "completed": completed,
        "ahead": ahead,
        "on_time": on_time,
        "lagging": lagging,
        "delayed_pending": delayed_pending
    }

