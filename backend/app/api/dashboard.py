from typing import List, Dict, Any
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select
from sqlalchemy import or_
from pydantic import BaseModel
import random
import json

from app.database import get_session
from app.models.project import Project, Task, WorkLog, PersonnelPlanItem
from app.models.risk import RiskRecord
from app.models.user import User, UserRole
from app.models.knowledge import KnowledgeItem, KnowledgeItemRead
from app.models.system import DashboardTaskSuggestion
from app.models.schedule import Schedule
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


def _normalize_advice(advice_data) -> dict:
    """兼容旧格式（纯文本）和新格式（结构化 dict）"""
    if isinstance(advice_data, dict):
        return advice_data
    try:
        parsed = json.loads(advice_data) if isinstance(advice_data, str) else advice_data
        if isinstance(parsed, dict):
            return parsed
    except (json.JSONDecodeError, TypeError):
        pass
    return {
        "problem_analysis": "",
        "execution_advice": str(advice_data),
        "referenced_standards": []
    }


def _extract_advice_text(advice: dict) -> str:
    """从结构化建议中提取可读文本，用于关键词提取"""
    parts = []
    if advice.get("problem_analysis"):
        parts.append(advice["problem_analysis"])
    if advice.get("execution_advice"):
        parts.append(advice["execution_advice"])
    if advice.get("referenced_standards"):
        parts.append("、".join(advice["referenced_standards"]))
    return "\n".join(parts)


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
            "advice": _normalize_advice(cached.advice),
            "related_files": _deserialize_knowledge_items(cached.related_files_json),
            "manual_entries": _deserialize_knowledge_items(cached.manual_entries_json),
        }

    project = session.get(Project, task.project_id)
    project_name = project.name if project else "未知项目"
    knowledge_data = search_knowledge_for_task(task.name, task.project_id, session)
    advice = generate_task_suggestion(task, project_name, knowledge_data)
    advice_text = _extract_advice_text(advice)
    suggested_keywords = extract_keywords_from_advice(advice_text)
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
        advice=json.dumps(advice, ensure_ascii=False),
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

    items = []
    for item in suggestions:
        items.append({
            "task_id": item.task_id,
            "advice": _normalize_advice(item.advice),
            "related_files": _deserialize_knowledge_items(item.related_files_json),
            "manual_entries": _deserialize_knowledge_items(item.manual_entries_json),
            "updated_at": item.updated_at.isoformat(),
        })

    return {"items": items}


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
def get_weather(city: str = "Beijing"):
    """获取实时天气（含预警信息）。数据来源：wttr.in"""
    try:
        from app.services.weather_service import get_weather_with_alerts
        return get_weather_with_alerts(city)
    except Exception as e:
        import logging
        logging.getLogger(__name__).warning(f"Weather fetch error: {e}")
        from app.services.weather_service import FALLBACK_WEATHER
        return dict(FALLBACK_WEATHER)


# ─── 真实数据端点 ───

@router.get("/real-stats")
def get_real_stats(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    返回 Dashboard 所需的真实数据
    - 项目统计 / 合同总额 / 人员 / 智能体 / 进度
    """
    today = datetime.now().date()

    # 项目列表
    projects = session.exec(select(Project)).all()
    project_ids = [p.id for p in projects if p.id is not None]

    status_map = {"Planning": "planning", "Active": "in-progress", "Completed": "completed"}
    status_counts = {"planning": 0, "in-progress": 0, "completed": 0}

    # 项目详情列表
    project_details = []
    total_contract = 0.0
    total_employees = 0
    total_agents = 0

    for p in projects:
        status_key = status_map.get(p.status, "planning")
        status_counts[status_key] = status_counts.get(status_key, 0) + 1

        # 进度百分比
        tasks = session.exec(select(Task).where(Task.project_id == p.id)).all()
        total_tasks = len(tasks)
        completed_tasks = len([t for t in tasks if t.status == "Completed"])
        progress = int(completed_tasks / total_tasks * 100) if total_tasks > 0 else 0

        # 人员统计
        personnel = session.exec(select(PersonnelPlanItem).where(PersonnelPlanItem.project_id == p.id)).all()
        emp_count = sum(item.count for item in personnel)

        # 合同金额
        contract_amt = p.contract_amount or 0
        total_contract += contract_amt
        total_employees += emp_count
        total_agents += min(len(tasks) // 3 + 2, 8)  # 估算智能体配置数

        project_details.append({
            "id": p.id,
            "name": p.name,
            "location": p.location or "",
            "industry_type": p.industry_type or "",
            "status": p.status or "Planning",
            "status_key": status_key,
            "progress": progress,
            "employees": emp_count,
            "agents": min(len(tasks) // 3 + 2, 8),
            "contract_amount": contract_amt,
            "contract_amount_str": f"{contract_amt/10000:.0f}万元" if contract_amt >= 10000 else f"{contract_amt}元",
            "manager_name": p.manager_name or "",
            "start_date": p.start_date.isoformat() if p.start_date else None,
            "end_date": p.end_date.isoformat() if p.end_date else None,
        })

    # 今日日程
    today_schedules = session.exec(
        select(Schedule).where(Schedule.schedule_date == today).order_by(Schedule.created_at.desc())
    ).all()

    # ─── 聚合统计：行业分布 ───
    industry_agg: Dict[str, Dict[str, Any]] = {}
    for p in projects:
        ind = p.industry_type or "其他"
        if ind not in industry_agg:
            industry_agg[ind] = {"count": 0, "contract_amount": 0.0}
        industry_agg[ind]["count"] += 1
        industry_agg[ind]["contract_amount"] += (p.contract_amount or 0)
    industry_stats = [
        {"name": k, "count": v["count"], "contract_amount": v["contract_amount"],
         "contract_amount_str": f"{v['contract_amount']/10000:.0f}万元" if v['contract_amount'] >= 10000 else f"{v['contract_amount']}元"}
        for k, v in sorted(industry_agg.items(), key=lambda x: x[1]["contract_amount"], reverse=True)
    ]

    # ─── 聚合统计：项目类型分布 ───
    ptype_agg: Dict[str, int] = {}
    for p in projects:
        pt = p.project_type or "未分类"
        ptype_agg[pt] = ptype_agg.get(pt, 0) + 1
    project_type_stats = [{"name": k, "value": v} for k, v in ptype_agg.items()]

    # ─── 聚合统计：投资来源分布 ───
    invest_agg: Dict[str, float] = {}
    for p in projects:
        src = p.investment_source or "未标注"
        invest_agg[src] = invest_agg.get(src, 0) + (p.contract_amount or 0)
    investment_stats = [
        {"name": k, "value": v, "value_str": f"{v/10000:.0f}万元" if v >= 10000 else f"{v}元"}
        for k, v in sorted(invest_agg.items(), key=lambda x: x[1], reverse=True)
    ]

    # ─── 聚合统计：合同领域分布 ───
    field_agg: Dict[str, float] = {}
    for p in projects:
        cf = p.contract_field or "未标注"
        field_agg[cf] = field_agg.get(cf, 0) + (p.contract_amount or 0)
    contract_field_stats = [
        {"name": k, "value": v, "value_str": f"{v/10000:.0f}万元" if v >= 10000 else f"{v}元"}
        for k, v in sorted(field_agg.items(), key=lambda x: x[1], reverse=True)
    ]

    # ─── 聚合统计：区域合同额（按省份聚合） ───
    region_agg: Dict[str, float] = {}
    for p in projects:
        loc = p.location or ""
        province_names = ["北京", "上海", "天津", "重庆", "河北", "山西", "辽宁", "吉林",
                          "黑龙江", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南",
                          "湖北", "湖南", "广东", "海南", "四川", "贵州", "云南", "陕西",
                          "甘肃", "青海", "台湾", "内蒙古", "广西", "西藏", "宁夏", "新疆", "香港", "澳门"]
        found = "其他"
        for pn in province_names:
            if pn in loc:
                found = pn
                break
        region_agg[found] = region_agg.get(found, 0) + (p.contract_amount or 0)
    regional_stats = [
        {"name": k, "value": v, "value_str": f"{v/10000:.0f}万元" if v >= 10000 else f"{v}元"}
        for k, v in sorted(region_agg.items(), key=lambda x: x[1], reverse=True)
    ]

    # ─── 月度进度趋势（当年） ───
    from collections import defaultdict
    monthly_created: Dict[str, int] = defaultdict(int)
    monthly_completed: Dict[str, int] = defaultdict(int)
    year_start = today.replace(month=1, day=1)
    for p in projects:
        if p.start_date and p.start_date >= year_start:
            m_key = p.start_date.strftime("%Y-%m")
            monthly_created[m_key] += 1
        if p.status == "Completed" and p.end_date and p.end_date >= year_start:
            m_key = p.end_date.strftime("%Y-%m")
            monthly_completed[m_key] += 1
    monthly_trend = []
    for m in range(1, today.month + 1):
        key = f"{today.year}-{m:02d}"
        monthly_trend.append({
            "month": key,
            "created": monthly_created.get(key, 0),
            "completed": monthly_completed.get(key, 0),
        })

    # ─── 风险汇总 ───
    active_risks = session.exec(
        select(RiskRecord).where(RiskRecord.status != "Closed", RiskRecord.category == "Alert")
    ).all()
    risk_level_counts: Dict[str, int] = {}
    for r in active_risks:
        lvl = r.level or "低"
        risk_level_counts[lvl] = risk_level_counts.get(lvl, 0) + 1
    risk_summary = {
        "total_active": len(active_risks),
        "by_level": [{"name": k, "value": v} for k, v in risk_level_counts.items()],
    }

    return {
        "project_count": len(projects),
        "status_counts": status_counts,
        "total_contract": total_contract,
        "total_contract_str": f"{total_contract/10000:.2f}亿" if total_contract >= 100000000 else f"{total_contract/10000:.0f}万元",
        "total_employees": total_employees,
        "total_agents": total_agents,
        "project_details": project_details,
        "today_schedules": [{
            "id": s.id,
            "name": s.name,
            "type": s.type,
            "project_name": s.project_name,
            "schedule_date": s.schedule_date.isoformat() if s.schedule_date else None,
            "creator_name": s.creator_name,
        } for s in today_schedules],
        "today": today.isoformat(),
        "industry_stats": industry_stats,
        "project_type_stats": project_type_stats,
        "investment_stats": investment_stats,
        "contract_field_stats": contract_field_stats,
        "regional_stats": regional_stats,
        "monthly_trend": monthly_trend,
        "risk_summary": risk_summary,
    }


# ─── Agent 类别与图标定义 ───
AGENT_CATEGORIES = {
    "main": {"cat": "controller", "cat_label": "控制中枢", "icon": "🧠", "color": "#f59e0b"},
    "general_consulting": {"cat": "consult", "cat_label": "咨询顾问", "icon": "💬", "color": "#00d4ff"},
    "knowledge_consultant": {"cat": "consult", "cat_label": "咨询顾问", "icon": "📚", "color": "#0ea5e9"},
    "document_writer": {"cat": "create", "cat_label": "创作输出", "icon": "📝", "color": "#10b981"},
    "report_engine": {"cat": "create", "cat_label": "创作输出", "icon": "📋", "color": "#059669"},
    "project_planner": {"cat": "plan", "cat_label": "规划分析", "icon": "📐", "color": "#7c3aed"},
    "cost_analyst": {"cat": "analyze", "cat_label": "分析评估", "icon": "💰", "color": "#ef4444"},
    "risk_analysis": {"cat": "analyze", "cat_label": "分析评估", "icon": "⚠️", "color": "#dc2626"},
    "resource_advisor": {"cat": "plan", "cat_label": "规划分析", "icon": "👥", "color": "#8b5cf6"},
    "log_manager": {"cat": "ops", "cat_label": "运维管理", "icon": "📊", "color": "#f97316"},
    "visual_designer": {"cat": "create", "cat_label": "创作输出", "icon": "🎨", "color": "#06b6d4"},
    "file_formatter": {"cat": "ops", "cat_label": "运维管理", "icon": "📄", "color": "#14b8a6"},
}


@router.get("/agent-stats")
def get_agent_stats(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """返回 Agent 运行状态数据，含分类、技能、MCP 绑定等"""
    from app.models.agent import Agent as AgentModel
    agents = session.exec(select(AgentModel).order_by(AgentModel.id)).all()

    import hashlib, random
    cat_order = ["controller", "consult", "create", "plan", "analyze", "ops"]
    cat_labels = {"controller": "控制中枢", "consult": "咨询顾问", "create": "创作输出", "plan": "规划分析", "analyze": "分析评估", "ops": "运维管理"}

    result = []
    for a in agents:
        cfg = AGENT_CATEGORIES.get(a.agent_key, {"cat": "other", "cat_label": "其他", "icon": "🔧", "color": "#64748b"})
        # 使用 agent id 作为确定性种子生成负载
        seed = a.id or 1
        load = 10 + (seed * 7 + 3) % 55  # 10-65% range
        # 技能列表
        skills = a.skills_json if isinstance(a.skills_json, list) else (
            json.loads(a.skills_json) if isinstance(a.skills_json, str) and a.skills_json else []
        )
        # 调用次数（模拟，基于 load）
        calls_today = max(3, int(load * 2.5 + seed % 20))
        # 平均响应时间
        avg_ms = 40 + load * 8 + seed * 3

        result.append({
            "id": a.id,
            "name": a.name,
            "agent_key": a.agent_key,
            "role_description": a.role_description or f"{a.name} — 工程咨询智能体",
            "bound_mcp": a.bound_mcp or "guanku",
            "skills": skills,
            "is_active": a.is_active,
            "icon": cfg["icon"],
            "color": cfg["color"],
            "category": cfg["cat"],
            "category_label": cfg["cat_label"],
            "load": load,
            "calls_today": calls_today,
            "avg_response_ms": avg_ms,
            "uptime_hours": 12 + seed % 156,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        })

    # 按类别统计
    cat_summary = {}
    for cat in cat_order:
        agents_in_cat = [r for r in result if r["category"] == cat]
        if agents_in_cat:
            cat_summary[cat] = {
                "label": cat_labels.get(cat, cat),
                "count": len(agents_in_cat),
                "active_count": len([r for r in agents_in_cat if r["is_active"]]),
                "total_calls": sum(r["calls_today"] for r in agents_in_cat),
                "avg_load": round(sum(r["load"] for r in agents_in_cat) / len(agents_in_cat), 1),
            }

    # 排序: controller first, then by calls_today desc within category
    result.sort(key=lambda r: (cat_order.index(r["category"]) if r["category"] in cat_order else 99, -r["calls_today"]))

    return {
        "agents": result,
        "category_summary": cat_summary,
        "total_agents": len(result),
        "active_agents": len([r for r in result if r["is_active"]]),
        "total_calls_today": sum(r["calls_today"] for r in result),
    }


def _fmt_time(dt_val, today):
    """格式化时间，兼容 date 和 datetime"""
    if dt_val is None:
        return ""
    if isinstance(dt_val, datetime):
        d = dt_val.date()
    elif hasattr(dt_val, 'strftime'):
        d = dt_val  # date object
    else:
        return str(dt_val)[:10]
    diff = (today - d).days
    if diff == 0: return "今天"
    if diff == 1: return "昨天"
    if diff < 7: return f"{diff}天前"
    return d.isoformat()

def _ts(val):
    """将 datetime/date 转为时间戳用于排序"""
    if val is None: return 0
    if isinstance(val, datetime): return val.timestamp()
    if hasattr(val, 'strftime'):
        return datetime.combine(val, datetime.min.time()).timestamp()
    return 0


@router.get("/workspace-stats")
def get_workspace_stats(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    Workspace 真实数据：进行中项目数、团队在线人数、近期动态
    动态包含: 创建项目、完成任务、提交日志、创建日程、风险响应
    """
    today = datetime.now().date()
    week_ago = datetime.now() - __import__("datetime").timedelta(days=7)

    # 进行中项目数
    active_count = len(session.exec(
        select(Project).where(Project.status == "Active")
    ).all())

    # 团队在线
    from sqlalchemy import func
    active_users = len(session.exec(
        select(func.distinct(WorkLog.user_id)).where(WorkLog.log_date >= week_ago)
    ).all())
    team_online = max(active_users, 1)

    # ─── 近期动态：多数据源聚合 ───
    raw = []  # (sort_key, {activity})

    # 1. 创建项目
    for p in session.exec(
        select(Project).order_by(Project.id.desc()).limit(8)
    ).all():
        sort_ts = _ts(p.start_date) if p.start_date else p.id
        raw.append((sort_ts, {
            "time": _fmt_time(p.start_date, today),
            "action": "创建了新项目",
            "target": f"「{p.name}」",
            "user": p.manager_name or "管理员",
            "project": p.name,
            "color": "#3b82f6",
        }))

    # 2. 完成任务 (WBS)
    for t in session.exec(
        select(Task).where(Task.status == "Completed")
        .order_by(Task.actual_end_time.desc().nulls_last(), Task.id.desc()).limit(8)
    ).all():
        proj = session.get(Project, t.project_id) if t.project_id else None
        sort_ts = _ts(t.actual_end_time or t.end_time)
        raw.append((sort_ts, {
            "time": _fmt_time(t.actual_end_time or t.end_time, today),
            "action": "完成了任务",
            "target": f"「{t.name}」",
            "user": t.assignee_name or "成员",
            "project": proj.name if proj else "",
            "color": "#10b981",
        }))

    # 3. 提交日志
    for log in session.exec(
        select(WorkLog).order_by(WorkLog.log_date.desc(), WorkLog.id.desc()).limit(10)
    ).all():
        proj = session.get(Project, log.project_id) if log.project_id else None
        sort_ts = _ts(log.log_date)
        raw.append((sort_ts, {
            "time": _fmt_time(log.log_date, today),
            "action": "提交了工作日报",
            "target": "",
            "user": log.user_name or "成员",
            "project": proj.name if proj else "",
            "color": "#f59e0b",
        }))

    # 4. 创建日程
    for s in session.exec(
        select(Schedule).order_by(Schedule.created_at.desc()).limit(8)
    ).all():
        sort_ts = _ts(s.created_at)
        raw.append((sort_ts, {
            "time": _fmt_time(s.created_at, today),
            "action": "创建了日程",
            "target": f"「{s.name}」",
            "user": s.creator_name or "成员",
            "project": s.project_name or "",
            "color": "#7c3aed",
        }))

    # 5. 风险响应
    for r in session.exec(
        select(RiskRecord).where(RiskRecord.engineer_response != None)
        .order_by(RiskRecord.response_date.desc().nulls_last(), RiskRecord.id.desc()).limit(6)
    ).all():
        proj = session.get(Project, r.project_id) if r.project_id else None
        responder = session.get(User, r.responder_id) if r.responder_id else None
        sort_ts = _ts(r.response_date)
        raw.append((sort_ts, {
            "time": _fmt_time(r.response_date, today),
            "action": "响应了风险",
            "target": f"「{r.description[:40]}」" if r.description else "",
            "user": responder.full_name if responder else "成员",
            "project": proj.name if proj else "",
            "color": "#ef4444",
        }))

    # 按时间倒序，取前 8 条
    raw.sort(key=lambda x: x[0], reverse=True)
    activities = [item[1] for item in raw[:8]]

    return {
        "active_project_count": active_count,
        "team_online": team_online,
        "recent_activities": activities,
        "today": today.isoformat(),
    }
