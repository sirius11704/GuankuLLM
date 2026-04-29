from typing import List, Dict, Any
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select
from sqlalchemy import or_
from pydantic import BaseModel
import random
import requests
import json

from app.database import get_session
from app.models.project import Project, Task, WorkLog, PersonnelPlanItem
from app.models.risk import RiskRecord
from app.models.user import User, UserRole
from app.models.knowledge import KnowledgeItem, KnowledgeItemRead
from app.models.system import DashboardTaskSuggestion
from app.services.knowledge_service import search_knowledge_for_task, generate_task_suggestion, extract_keywords_from_advice, search_files_by_keywords
from app.services.news_scheduler import NEWS_CACHE
from app.api import deps

router = APIRouter()


class TaskSuggestionRequest(BaseModel):
    task_id: int


def _get_project_ids_for_user(session: Session, current_user: User) -> List[int]:
    if current_user.role == UserRole.ADMIN:
        return [p.id for p in session.exec(select(Project)).all() if p.id is not None]

    project_ids = set()

    managed_projects = session.exec(select(Project).where(Project.manager_id == current_user.id)).all()
    for project in managed_projects:
        if project.id is not None:
            project_ids.add(project.id)

    tasks = session.exec(select(Task).where(Task.assignee_id == current_user.id)).all()
    for task in tasks:
        if task.project_id is not None:
            project_ids.add(task.project_id)

    personnel_items = session.exec(select(PersonnelPlanItem)).all()
    for item in personnel_items:
        if any(user.id == current_user.id for user in item.assigned_users) and item.project_id is not None:
            project_ids.add(item.project_id)

    return list(project_ids)


def _risk_progress_text(risk: RiskRecord) -> str:
    if getattr(risk, "category", None) != "Alert":
        return ""
    if risk.status == "Closed":
        return "已完成"
    if risk.engineer_response and getattr(risk, "approval_status", None) == "Submitted":
        return "处理中"
    return "未处理"


def _serialize_knowledge_items(items: List[KnowledgeItem]) -> List[Dict[str, Any]]:
    serialized = []
    for item in items:
        data = KnowledgeItemRead.from_orm(item).dict()
        for key, value in list(data.items()):
            if isinstance(value, datetime):
                data[key] = value.isoformat()
        serialized.append(data)
    return serialized


def _deserialize_knowledge_items(items_json: str) -> List[Dict[str, Any]]:
    if not items_json:
        return []
    try:
        data = json.loads(items_json)
        return data if isinstance(data, list) else []
    except Exception:
        return []


@router.get("/news")
def get_industry_news(refresh: bool = False):
    if refresh:
        from app.services.news_scheduler import fetch_construction_news
        try:
            fetch_construction_news()
        except Exception as e:
            print(f"Manual news refresh failed: {e}")

    if not NEWS_CACHE["news"] and not NEWS_CACHE["policies"]:
        return {
            "news": [
                {
                    "id": 1,
                    "title": "系统正在初始化新闻聚合服务...",
                    "source": "系统",
                    "date": datetime.now().strftime("%Y-%m-%d"),
                    "url": "#",
                    "heat": 0,
                    "summary": "系统将优先展示真实抓取的行业资讯与政策信息。"
                }
            ],
            "policies": [],
            "last_updated": NEWS_CACHE.get("last_updated"),
            "status": NEWS_CACHE.get("status", "idle"),
            "message": NEWS_CACHE.get("message", "正在初始化"),
            "sources": NEWS_CACHE.get("sources", [])
        }

    return {
        "news": NEWS_CACHE["news"],
        "policies": NEWS_CACHE["policies"],
        "last_updated": NEWS_CACHE.get("last_updated"),
        "status": NEWS_CACHE.get("status", "ready"),
        "message": NEWS_CACHE.get("message", ""),
        "sources": NEWS_CACHE.get("sources", [])
    }


@router.get("/notifications")
def get_notifications(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    notifications = []
    today = datetime.now().date()

    if current_user.role != UserRole.ADMIN:
        has_log = session.exec(select(WorkLog).where(WorkLog.user_id == current_user.id, WorkLog.log_date == today)).first()
        if not has_log:
            notifications.append({
                "type": "warning",
                "title": "日志未填报",
                "message": "您今日尚未填写工作日志，请及时填报。",
                "action": "fill_log"
            })

    recent_files = session.exec(select(KnowledgeItem).where(KnowledgeItem.upload_date >= datetime.now() - timedelta(hours=24))).all()
    if recent_files:
        latest = recent_files[0]
        notifications.append({
            "type": "info",
            "title": "新文档上传",
            "message": f"系统最近上传了 {len(recent_files)} 份新文档（如：{latest.title}），请关注。",
            "action": "view_files"
        })

    if current_user.role == UserRole.PROJECT_MANAGER:
        managed_projects = session.exec(select(Project.id).where(Project.manager_id == current_user.id)).all()
        if managed_projects:
            pending_logs = session.exec(select(WorkLog).where(WorkLog.status == "Submitted", WorkLog.project_id.in_(managed_projects))).all()
            if pending_logs:
                notifications.append({
                    "type": "primary",
                    "title": "待审批日志",
                    "message": f"有 {len(pending_logs)} 条工作日志待审核（如：{pending_logs[0].user_name}），请尽快处理。",
                    "action": "approve_log"
                })

            risk_reports = session.exec(select(RiskRecord).where(
                RiskRecord.project_id.in_(managed_projects),
                RiskRecord.approval_status == "Submitted"
            )).all()
            if risk_reports:
                notifications.append({
                    "type": "warning",
                    "title": "待审批风险汇报",
                    "message": f"有 {len(risk_reports)} 条风险汇报待审批（如：{risk_reports[0].description}）。",
                    "action": "view_risk"
                })

    if current_user.role == UserRole.ENGINEER:
        urged_risks = session.exec(
            select(RiskRecord).where(RiskRecord.assignee_id == current_user.id, RiskRecord.status != "Closed", RiskRecord.is_urged == True)
        ).all()
        if urged_risks:
            notifications.append({
                "type": "warning",
                "title": "风险整改督办",
                "message": f"管理员督促您尽快处理 {len(urged_risks)} 项风险（如：{urged_risks[0].description}），请前往汇报。",
                "action": "view_risk"
            })

        actionable_risks = session.exec(
            select(RiskRecord).where(
                RiskRecord.assignee_id == current_user.id,
                RiskRecord.status != "Closed"
            )
        ).all()
        if actionable_risks:
            notifications.append({
                "type": "info",
                "title": "风险预警待处理",
                "message": f"您有 {len(actionable_risks)} 条风险需要处理（如：{actionable_risks[0].description}）。",
                "action": "view_risk"
            })

        new_tasks = session.exec(
            select(Task)
            .where(Task.assignee_id == current_user.id)
            .order_by(Task.id.desc())
            .limit(5)
        ).all()
        if new_tasks:
            notifications.append({
                "type": "info",
                "title": "新任务分配",
                "message": f"管理员为您分派了 {len(new_tasks)} 项新工作（如：{new_tasks[0].name}），请查看。",
                "action": "view_task"
            })

    return {"notifications": notifications}


@router.post("/task-suggestion")
def get_task_suggestion(
    req: TaskSuggestionRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    task = session.get(Task, req.task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    cached = session.exec(
        select(DashboardTaskSuggestion).where(
            DashboardTaskSuggestion.user_id == current_user.id,
            DashboardTaskSuggestion.task_id == req.task_id,
        )
    ).first()
    if cached:
        return {
            "advice": cached.advice,
            "related_files": _deserialize_knowledge_items(cached.related_files_json),
            "manual_entries": _deserialize_knowledge_items(cached.manual_entries_json),
        }

    project = session.get(Project, task.project_id)
    project_name = project.name if project else "未知项目"
    knowledge_data = search_knowledge_for_task(task.name, task.project_id, session)
    advice = generate_task_suggestion(task, project_name, knowledge_data)
    suggested_keywords = extract_keywords_from_advice(advice)
    extra_files = search_files_by_keywords(suggested_keywords, session)

    existing_ids = {item.id for item in knowledge_data["related_files"]}
    for f in extra_files:
        if f.id not in existing_ids:
            knowledge_data["related_files"].append(f)
            existing_ids.add(f.id)

    files_response = _serialize_knowledge_items(knowledge_data["related_files"])
    manual_response = _serialize_knowledge_items(knowledge_data["manual_entries"])

    cached = DashboardTaskSuggestion(
        user_id=current_user.id,
        task_id=req.task_id,
        advice=advice,
        related_files_json=json.dumps(files_response, ensure_ascii=False),
        manual_entries_json=json.dumps(manual_response, ensure_ascii=False),
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )
    session.add(cached)
    session.commit()

    return {
        "advice": advice,
        "related_files": files_response,
        "manual_entries": manual_response
    }


@router.get("/task-suggestions")
def get_cached_task_suggestions(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    suggestions = session.exec(
        select(DashboardTaskSuggestion)
        .where(DashboardTaskSuggestion.user_id == current_user.id)
        .order_by(DashboardTaskSuggestion.updated_at.desc())
    ).all()

    return {
        "items": [
            {
                "task_id": item.task_id,
                "advice": item.advice,
                "related_files": _deserialize_knowledge_items(item.related_files_json),
                "manual_entries": _deserialize_knowledge_items(item.manual_entries_json),
                "updated_at": item.updated_at.isoformat(),
            }
            for item in suggestions
        ]
    }


@router.get("/stats")
def get_dashboard_stats(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    try:
        project_ids = set(_get_project_ids_for_user(session, current_user))
        managed_ids = []

        if current_user.role == UserRole.ADMIN:
            tasks = session.exec(select(Task)).all()
        elif current_user.role == UserRole.PROJECT_MANAGER:
            managed_projects = session.exec(select(Project).where(Project.manager_id == current_user.id)).all()
            managed_ids = [p.id for p in managed_projects if p.id is not None]
            managed_tasks = session.exec(select(Task).where(Task.project_id.in_(managed_ids))).all() if managed_ids else []
            assigned_tasks = session.exec(select(Task).where(Task.assignee_id == current_user.id)).all()
            all_tasks = managed_tasks + assigned_tasks
            seen_ids = set()
            tasks = []
            for t in all_tasks:
                if t.id not in seen_ids:
                    tasks.append(t)
                    seen_ids.add(t.id)
        else:
            tasks = session.exec(select(Task).where(Task.assignee_id == current_user.id)).all()

        def to_date(v):
            if v is None:
                return None
            if hasattr(v, "date") and callable(getattr(v, "date", None)):
                try:
                    return v.date()
                except Exception:
                    pass
            return None

        today = datetime.now().date()
        todo_today_count = 0
        for t in tasks:
            if t.status != "Completed":
                start = to_date(t.start_time)
                end = to_date(t.end_time)
                if start and end and start <= today <= end:
                    todo_today_count += 1
                elif end and end == today:
                    todo_today_count += 1
                elif not start and not end:
                    todo_today_count += 1

        first_day = today.replace(day=1)
        completed_monthly_count = 0
        for t in tasks:
            if t.status == "Completed" and t.actual_end_time:
                actual_end = to_date(t.actual_end_time)
                if actual_end and actual_end >= first_day:
                    completed_monthly_count += 1

        handled_risks_count = 0
        risk_stats = []
        if current_user.role in [UserRole.PROJECT_MANAGER, UserRole.ADMIN, UserRole.ENGINEER]:
            if current_user.role == UserRole.ADMIN:
                handled_risks = session.exec(select(RiskRecord).where(RiskRecord.status == "Closed")).all()
                active_risks = session.exec(select(RiskRecord).where(RiskRecord.status != "Closed", RiskRecord.category == "Alert")).all()
            elif current_user.role == UserRole.PROJECT_MANAGER:
                handled_risks = session.exec(select(RiskRecord).where(RiskRecord.project_id.in_(managed_ids), RiskRecord.status == "Closed")).all() if managed_ids else []
                active_risks = session.exec(select(RiskRecord).where(RiskRecord.project_id.in_(managed_ids), RiskRecord.status != "Closed", RiskRecord.category == "Alert")).all() if managed_ids else []
            else:
                handled_risks = session.exec(select(RiskRecord).where(RiskRecord.assignee_id == current_user.id, RiskRecord.status == "Closed")).all()
                active_risks = session.exec(select(RiskRecord).where(RiskRecord.assignee_id == current_user.id, RiskRecord.status != "Closed", RiskRecord.category == "Alert")).all()

            handled_risks_count = len(handled_risks)
            stats_map = {}
            for risk in active_risks:
                project = session.get(Project, risk.project_id) if risk.project_id else None
                project_name = project.name if project else "未知项目"
                stats_map[project_name] = stats_map.get(project_name, 0) + 1
            risk_stats = [{"name": k, "value": v} for k, v in stats_map.items()]

        return {
            "project_count": len(project_ids),
            "todo_today": todo_today_count,
            "completed_monthly": completed_monthly_count,
            "handled_risks_count": handled_risks_count,
            "risk_stats": risk_stats,
        }
    except Exception as e:
        print(f"Dashboard stats error: {e}")
        return {
            "project_count": 0,
            "todo_today": 0,
            "completed_monthly": 0,
            "handled_risks_count": 0,
            "risk_stats": [],
        }


@router.get("/calendar-tasks")
def get_calendar_tasks(
    date: str = Query(...),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    try:
        target_date = datetime.strptime(date, "%Y-%m-%d").date()

        if current_user.role == UserRole.ADMIN:
            tasks = session.exec(select(Task)).all()
        elif current_user.role == UserRole.PROJECT_MANAGER:
            managed_projects = session.exec(select(Project).where(Project.manager_id == current_user.id)).all()
            managed_ids = [p.id for p in managed_projects if p.id is not None]
            managed_tasks = session.exec(select(Task).where(Task.project_id.in_(managed_ids))).all() if managed_ids else []
            assigned_tasks = session.exec(select(Task).where(Task.assignee_id == current_user.id)).all()
            all_tasks = managed_tasks + assigned_tasks
            seen = set()
            tasks = []
            for item in all_tasks:
                if item.id not in seen:
                    tasks.append(item)
                    seen.add(item.id)
        else:
            tasks = session.exec(select(Task).where(Task.assignee_id == current_user.id)).all()

        result = []
        for task in tasks:
            start = task.start_time.date() if task.start_time else None
            end = task.end_time.date() if task.end_time else None
            if start and end and start <= target_date <= end:
                project = session.get(Project, task.project_id) if task.project_id else None
                result.append({
                    "id": task.id,
                    "name": task.name,
                    "status": task.status,
                    "project_id": task.project_id,
                    "end_time": task.end_time.isoformat() if task.end_time else None,
                    "actual_end_time": task.actual_end_time.isoformat() if task.actual_end_time else None,
                    "project_name": project.name if project else None,
                })
            elif end and end == target_date:
                project = session.get(Project, task.project_id) if task.project_id else None
                result.append({
                    "id": task.id,
                    "name": task.name,
                    "status": task.status,
                    "project_id": task.project_id,
                    "end_time": task.end_time.isoformat() if task.end_time else None,
                    "actual_end_time": task.actual_end_time.isoformat() if task.actual_end_time else None,
                    "project_name": project.name if project else None,
                })

        return result
    except Exception as e:
        print(f"Dashboard calendar tasks error: {e}", flush=True)
        return []


@router.get("/risks-pending")
def get_pending_risks(session: Session = Depends(get_session), current_user: User = Depends(deps.get_current_user)):
    try:
        if current_user.role == UserRole.ADMIN:
            risks = session.exec(select(RiskRecord).where(RiskRecord.status != "Closed", RiskRecord.category == "Alert")).all()
        elif current_user.role == UserRole.PROJECT_MANAGER:
            managed_projects = session.exec(select(Project).where(Project.manager_id == current_user.id)).all()
            managed_ids = [p.id for p in managed_projects if p.id is not None]
            risks = session.exec(select(RiskRecord).where(RiskRecord.project_id.in_(managed_ids), RiskRecord.status != "Closed", RiskRecord.category == "Alert")).all() if managed_ids else []
        else:
            risks = session.exec(select(RiskRecord).where(RiskRecord.assignee_id == current_user.id, RiskRecord.status != "Closed", RiskRecord.category == "Alert")).all()

        result = []
        for risk in risks:
            project = session.get(Project, risk.project_id) if risk.project_id else None
            assignee = session.get(User, risk.assignee_id) if risk.assignee_id else None
            result.append({
                "id": risk.id,
                "description": risk.description,
                "level": risk.level,
                "risk_type": risk.category,
                "project_name": project.name if project else None,
                "assignee_name": assignee.full_name if assignee else None,
                "progress_status": _risk_progress_text(risk),
                "current_progress": _risk_progress_text(risk),
            })
        return result
    except Exception as e:
        print(f"Dashboard pending risks error: {e}", flush=True)
        return []


@router.get("/weather")
def get_weather():
    try:
        return {
            "city": "北京",
            "weather": "晴",
            "temp": "20°C"
        }
    except Exception:
        return {
            "city": "北京",
            "weather": "晴",
            "temp": "20°C"
        }
