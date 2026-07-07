"""
日程管理 API
独立于 WBS 进度计划，用于记录纠错行为和后评价补充
"""
from datetime import date, datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from app.database import get_session
from app.models.schedule import Schedule, ScheduleCreate, ScheduleRead
from app.models.user import User, UserRole
from app.models.project import Project
from app.api import deps

router = APIRouter()


@router.post("/", response_model=ScheduleRead)
def create_schedule(
    req: ScheduleCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.forbid_guest),
):
    project_name = None
    if req.project_id:
        project = session.get(Project, req.project_id)
        if project:
            project_name = project.name
    schedule = Schedule(
        name=req.name, description=req.description,
        project_id=req.project_id, project_name=project_name,
        schedule_date=req.schedule_date, type=req.type,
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
    if current_user.role != UserRole.ADMIN:
        from sqlalchemy import or_
        stmt = stmt.where(or_(Schedule.creator_id == current_user.id, Schedule.creator_id == None))
    stmt = stmt.order_by(Schedule.schedule_date.desc(), Schedule.created_at.desc())
    return session.exec(stmt).all()


@router.get("/today", response_model=List[ScheduleRead])
def get_today_schedules(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    today = date.today()
    stmt = select(Schedule).where(Schedule.schedule_date == today)
    if current_user.role != UserRole.ADMIN:
        from sqlalchemy import or_
        stmt = stmt.where(or_(Schedule.creator_id == current_user.id, Schedule.creator_id == None))
    stmt = stmt.order_by(Schedule.created_at.desc())
    return session.exec(stmt).all()


@router.get("/recent-activity", response_model=List[ScheduleRead])
def get_recent_activities(
    limit: int = Query(default=10, le=50),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    stmt = select(Schedule)
    if current_user.role != UserRole.ADMIN:
        from sqlalchemy import or_
        stmt = stmt.where(or_(Schedule.creator_id == current_user.id, Schedule.creator_id == None))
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
    from app.models.project import WorkLog
    today = date.today()
    has_written_today = session.exec(
        select(WorkLog).where(
            WorkLog.user_id == current_user.id,
            WorkLog.log_date == today,
            WorkLog.status.in_(["Submitted", "Saved"]),
        )
    ).first() is not None
    pending = session.exec(
        select(WorkLog).where(WorkLog.user_id == current_user.id, WorkLog.status == "Returned")
    ).all()
    return {"has_written_today": has_written_today, "pending_count": len(pending), "today": today.isoformat()}
