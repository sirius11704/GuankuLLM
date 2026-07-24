"""
日程管理 API
独立于 WBS 进度计划，用于记录纠错行为和后评价补充
"""
from datetime import date, datetime, time, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.database import get_session
from app.models.schedule import Schedule, ScheduleCreate, ScheduleRead
from app.models.user import User, UserRole
from app.models.project import Project
from app.api import deps

router = APIRouter()


def _apply_schedule_visibility(stmt, session: Session, current_user: User):
    """Keep schedule visibility server-enforced for every workspace endpoint."""
    if current_user.role in (UserRole.ADMIN, UserRole.COMPANY_LEADER):
        return stmt

    from sqlalchemy import or_

    conditions = [Schedule.creator_id == current_user.id]
    if current_user.role == UserRole.PROJECT_MANAGER:
        managed_project_ids = session.exec(
            select(Project.id).where(Project.manager_id == current_user.id)
        ).all()
        if managed_project_ids:
            conditions.append(Schedule.project_id.in_(managed_project_ids))
    return stmt.where(or_(*conditions))


@router.post("/", response_model=ScheduleRead)
def create_schedule(
    req: ScheduleCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.forbid_guest),
):
    project_name = None
    if req.project_id:
        project = session.get(Project, req.project_id)
        if not project:
            raise HTTPException(status_code=404, detail="关联项目不存在")
        project_name = project.name
    scheduled_at = req.scheduled_at or datetime.combine(req.schedule_date or date.today(), time.min)
    schedule = Schedule(
        name=req.name, description=req.description,
        project_id=req.project_id, project_name=project_name,
        schedule_date=scheduled_at.date(), scheduled_at=scheduled_at, type=req.type,
        creator_id=current_user.id, creator_name=current_user.full_name,
        source=req.source,
    )
    session.add(schedule); session.commit(); session.refresh(schedule)
    return schedule


@router.get("/", response_model=List[ScheduleRead])
def list_schedules(
    year: int = Query(default=None),
    month: int = Query(default=None),
    date_str: str = Query(default=None, alias="date"),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    stmt = select(Schedule)
    if date_str:
        try:
            target_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            stmt = stmt.where(Schedule.schedule_date == target_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="日期格式错误，请使用 YYYY-MM-DD")
    if year and month:
        start = date(year, month, 1)
        end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
        stmt = stmt.where(Schedule.schedule_date >= start, Schedule.schedule_date < end)
    stmt = _apply_schedule_visibility(stmt, session, current_user)
    stmt = stmt.order_by(Schedule.scheduled_at.desc(), Schedule.created_at.desc())
    return session.exec(stmt).all()


@router.get("/today", response_model=List[ScheduleRead])
def get_today_schedules(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    today = date.today()
    stmt = select(Schedule).where(Schedule.schedule_date == today)
    stmt = _apply_schedule_visibility(stmt, session, current_user)
    stmt = stmt.order_by(Schedule.scheduled_at.asc(), Schedule.created_at.asc())
    return session.exec(stmt).all()


@router.get("/team-agenda", response_model=List[ScheduleRead])
def get_team_agenda(
    days_before: int = Query(default=30, ge=0, le=365),
    days_after: int = Query(default=90, ge=1, le=365),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """Return a bounded, authorized feed of colleagues' schedules.

    The personal calendar stays focused on the caller, while this feed gives
    managers a paged view of team activity.  Applying the normal visibility
    rule first ensures this route never expands a user's schedule access.
    """
    start = date.today() - timedelta(days=days_before)
    end = date.today() + timedelta(days=days_after)
    stmt = select(Schedule).where(
        Schedule.creator_id != current_user.id,
        Schedule.schedule_date >= start,
        Schedule.schedule_date <= end,
    )
    stmt = _apply_schedule_visibility(stmt, session, current_user)
    stmt = stmt.order_by(
        Schedule.schedule_date.asc(),
        Schedule.scheduled_at.asc(),
        Schedule.created_at.asc(),
    ).offset(offset).limit(limit)
    return session.exec(stmt).all()


@router.get("/recent-activity", response_model=List[ScheduleRead])
def get_recent_activities(
    limit: int = Query(default=10, le=50),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    stmt = select(Schedule)
    stmt = _apply_schedule_visibility(stmt, session, current_user)
    stmt = stmt.order_by(Schedule.created_at.desc()).limit(limit)
    return session.exec(stmt).all()


@router.delete("/{schedule_id}")
def delete_schedule(
    schedule_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    schedule = session.get(Schedule, schedule_id)
    if not schedule:
        raise HTTPException(status_code=404, detail="日程不存在")
    if current_user.role != UserRole.ADMIN and schedule.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="只能删除自己的日程")
    session.delete(schedule); session.commit()
    return {"ok": True}


@router.get("/calendar-wbs")
def get_calendar_wbs_tasks(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    """
    获取工作台日历所需的 WBS 任务
    - 管理员/高级权限：所有项目所有任务
    - 普通人员：自己绑定的项目任务
    """
    from app.models.project import Task
    from app.models.project import PersonnelPlanItem
    from app.models.personnel import Personnel

    if current_user.role in (UserRole.ADMIN, UserRole.PROJECT_MANAGER):
        rows = session.exec(
            select(Task, Project.name).join(Project, Task.project_id == Project.id)
            .order_by(Task.start_time.asc())
        ).all()
    else:
        project_ids = set()
        for p in session.exec(select(Project).where(Project.manager_id == current_user.id)).all():
            if p.id: project_ids.add(p.id)
        for t in session.exec(select(Task).where(Task.assignee_id == current_user.id)).all():
            if t.project_id: project_ids.add(t.project_id)
        for item in session.exec(select(PersonnelPlanItem)).all():
            if any(u.id == current_user.id for u in item.assigned_users):
                if item.project_id: project_ids.add(item.project_id)
        if project_ids:
            rows = session.exec(
                select(Task, Project.name).join(Project, Task.project_id == Project.id)
                .where(Task.project_id.in_(project_ids))
                .order_by(Task.start_time.asc())
            ).all()
        else:
            rows = []

    tasks = []
    for task, proj_name in rows:
        tasks.append({
            "id": task.id,
            "name": task.name,
            "project_id": task.project_id,
            "project_name": proj_name or "未知项目",
            "start_time": task.start_time.isoformat() if task.start_time else None,
            "end_time": task.end_time.isoformat() if task.end_time else None,
            "status": task.status,
            "assignee_name": task.assignee_name or "未分配",
            "is_completed": task.is_completed,
        })

    return {"tasks": tasks, "total": len(tasks), "today": date.today().isoformat()}


@router.get("/badge-check")
def check_today_log(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    from app.services.daily_log_service import has_submitted_today
    today = date.today()
    has_written_today = has_submitted_today(session, current_user.id, today)
    return {"has_written_today": has_written_today, "pending_count": 0, "today": today.isoformat()}
