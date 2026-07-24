"""Workspace daily-log API with server-enforced personnel/project visibility."""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from app.api import deps
from app.database import get_session
from app.models.daily_log import DailyLog, DailyLogCreate, DailyLogRead, DailyLogUpdate
from app.models.user import User
from app.services.daily_log_service import (
    assigned_projects,
    can_delete_log,
    completion_summary,
    create_daily_log,
    get_visible_log,
    serialize_log,
    today_schedule_items,
    update_daily_log,
    _visible_log_stmt,
)

router = APIRouter()


def _error_from_exception(exc: Exception) -> HTTPException:
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/context")
def daily_log_context(
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.forbid_guest),
):
    """The immutable department, assigned project choices and schedule prompt."""
    schedules = today_schedule_items(session, current_user.id)
    return {
        "department": current_user.department or "",
        "available_projects": [
            {"id": project.id, "name": project.name}
            for project in assigned_projects(session, current_user)
        ],
        "today_schedules": [
            {
                "id": schedule.id,
                "name": schedule.name,
                "scheduled_at": schedule.scheduled_at,
                "project_name": schedule.project_name,
                "source": schedule.source,
                "source": schedule.source,
                "source": schedule.source,
            }
            for schedule in schedules
        ],
        "today": date.today(),
    }


@router.get("/status")
def log_completion_status(
    target_date: Optional[date] = Query(default=None),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    summary = completion_summary(session, current_user, target_date)
    return {
        "date": summary["date"],
        "total": summary["total"],
        "submitted": summary["submitted"],
        "missing": [
            {"id": user.id, "name": user.full_name or user.username, "department": user.department or ""}
            for user in summary["missing"]
        ],
    }


@router.get("/", response_model=List[DailyLogRead])
def list_daily_logs(
    target_date: Optional[date] = Query(default=None),
    user_id: Optional[int] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.get_current_user),
):
    stmt = _visible_log_stmt(session, current_user)
    if target_date:
        stmt = stmt.where(DailyLog.log_date == target_date)
    if user_id:
        stmt = stmt.where(DailyLog.user_id == user_id)
    logs = session.exec(
        stmt.order_by(DailyLog.log_date.desc(), DailyLog.updated_at.desc()).limit(limit)
    ).all()
    return [serialize_log(log, current_user) for log in logs]


@router.post("/", response_model=DailyLogRead)
def create_log(
    payload: DailyLogCreate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.forbid_guest),
):
    try:
        log = create_daily_log(
            session=session,
            current_user=current_user,
            log_type=payload.log_type,
            project_id=payload.project_id,
            content=payload.content,
            source="web",
        )
        return serialize_log(log, current_user)
    except (ValueError, PermissionError) as exc:
        raise _error_from_exception(exc)


@router.put("/{log_id}", response_model=DailyLogRead)
def edit_log(
    log_id: int,
    payload: DailyLogUpdate,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.forbid_guest),
):
    log = get_visible_log(session, log_id, current_user)
    if not log:
        raise HTTPException(status_code=404, detail="日志不存在或无查看权限")
    try:
        log = update_daily_log(session, log, current_user, payload.content)
        return serialize_log(log, current_user)
    except (ValueError, PermissionError) as exc:
        raise _error_from_exception(exc)


@router.delete("/{log_id}")
def delete_log(
    log_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(deps.forbid_guest),
):
    log = get_visible_log(session, log_id, current_user)
    if not log:
        raise HTTPException(status_code=404, detail="日志不存在或无查看权限")
    if not can_delete_log(log, current_user):
        raise HTTPException(status_code=403, detail="仅日志本人或管理员可以删除")
    session.delete(log)
    session.commit()
    return {"ok": True}
