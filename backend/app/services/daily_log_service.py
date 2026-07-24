"""Business rules for the unified department/project daily-log system."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Iterable, Optional

from sqlalchemy import and_, or_
from sqlmodel import Session, select

from app.models.daily_log import DailyLog
from app.models.project import PersonnelAssignment, PersonnelPlanItem, Project, Task
from app.models.schedule import Schedule
from app.models.user import User, UserRole


LOG_TYPES = {"department", "project"}
EDIT_WINDOW_DAYS = 1


@dataclass(frozen=True)
class AgendaItem:
    """A single personal agenda entry, regardless of its originating module."""

    id: int
    name: str
    scheduled_at: Optional[datetime]
    source: str
    project_id: Optional[int] = None
    project_name: Optional[str] = None
    description: Optional[str] = None
    schedule_type: str = "normal"
    reminder_user_name: Optional[str] = None


def is_department_manager(user: User) -> bool:
    """Department managers are identified by the personnel-directory position."""
    return bool(user.department and "经理" in (user.title or ""))


def assigned_project_ids(session: Session, user: User) -> set[int]:
    """Projects in which the user is explicitly assigned or is the appointed PM."""
    ids = set(session.exec(
        select(Project.id).where(Project.manager_id == user.id)
    ).all())
    rows = session.exec(
        select(PersonnelPlanItem.project_id)
        .join(
            PersonnelAssignment,
            PersonnelAssignment.personnel_plan_item_id == PersonnelPlanItem.id,
        )
        .where(PersonnelAssignment.user_id == user.id)
    ).all()
    ids.update(project_id for project_id in rows if project_id is not None)
    return ids


def assigned_projects(session: Session, user: User) -> list[Project]:
    ids = assigned_project_ids(session, user)
    if not ids:
        return []
    return session.exec(
        select(Project).where(Project.id.in_(ids)).order_by(Project.name)
    ).all()


def _managed_project_member_ids(session: Session, user: User) -> set[int]:
    managed_ids = set(session.exec(
        select(Project.id).where(Project.manager_id == user.id)
    ).all())
    if not managed_ids:
        return set()
    members = set(session.exec(
        select(PersonnelAssignment.user_id)
        .join(
            PersonnelPlanItem,
            PersonnelPlanItem.id == PersonnelAssignment.personnel_plan_item_id,
        )
        .where(PersonnelPlanItem.project_id.in_(managed_ids))
    ).all())
    members.discard(None)
    return members


def _visible_log_stmt(session: Session, current_user: User):
    """A single server-side visibility rule used by all log read paths."""
    stmt = select(DailyLog)
    if current_user.role in (UserRole.ADMIN, UserRole.COMPANY_LEADER):
        return stmt

    conditions = [DailyLog.user_id == current_user.id]
    managed_project_ids = set()
    if current_user.role == UserRole.PROJECT_MANAGER:
        managed_project_ids = set(session.exec(
            select(Project.id).where(Project.manager_id == current_user.id)
        ).all())
        if managed_project_ids:
            conditions.append(DailyLog.project_id.in_(managed_project_ids))
        project_member_ids = _managed_project_member_ids(session, current_user)
        if project_member_ids:
            conditions.append(DailyLog.user_id.in_(project_member_ids))

    if is_department_manager(current_user):
        conditions.append(
            (DailyLog.log_type == "department")
            & (DailyLog.department == current_user.department)
        )
    return stmt.where(or_(*conditions))


def get_visible_log(session: Session, log_id: int, current_user: User) -> Optional[DailyLog]:
    return session.exec(
        _visible_log_stmt(session, current_user).where(DailyLog.id == log_id)
    ).first()


def can_edit_log(log: DailyLog, current_user: User, today: Optional[date] = None) -> bool:
    """Authors may edit only on the log date and the following day."""
    if log.user_id != current_user.id:
        return False
    current_day = today or date.today()
    return current_day - timedelta(days=EDIT_WINDOW_DAYS) <= log.log_date <= current_day


def can_delete_log(log: DailyLog, current_user: User) -> bool:
    return current_user.role == UserRole.ADMIN or log.user_id == current_user.id


def serialize_log(log: DailyLog, current_user: User) -> dict:
    return {
        "id": log.id,
        "log_type": log.log_type,
        "department": log.department,
        "project_id": log.project_id,
        "project_name": log.project_name,
        "user_id": log.user_id,
        "user_name": log.user_name,
        "log_date": log.log_date,
        "content": log.content,
        "source": log.source,
        "created_at": log.created_at,
        "updated_at": log.updated_at,
        "can_edit": can_edit_log(log, current_user),
        "can_delete": can_delete_log(log, current_user),
    }


def create_daily_log(
    session: Session,
    current_user: User,
    log_type: str,
    content: str,
    project_id: Optional[int] = None,
    source: str = "web",
    log_date: Optional[date] = None,
) -> DailyLog:
    if log_type not in LOG_TYPES:
        raise ValueError("日志类型必须为部门日志或项目日志")
    content = (content or "").strip()
    if not content:
        raise ValueError("请填写工作内容")

    target_date = log_date or date.today()
    department = None
    project_name = None
    if log_type == "department":
        department = (current_user.department or "").strip()
        if not department:
            raise ValueError("当前账号未设置所属部门，无法提交部门日志")
        project_id = None
    else:
        if not project_id:
            raise ValueError("请选择当前任职的项目")
        permitted_ids = assigned_project_ids(session, current_user)
        if project_id not in permitted_ids:
            raise PermissionError("只能为当前任职的项目填写项目日志")
        project = session.get(Project, project_id)
        if not project:
            raise ValueError("关联项目不存在")
        project_name = project.name

    duplicate_stmt = select(DailyLog).where(
        DailyLog.user_id == current_user.id,
        DailyLog.log_date == target_date,
        DailyLog.log_type == log_type,
    )
    if log_type == "project":
        duplicate_stmt = duplicate_stmt.where(DailyLog.project_id == project_id)
    else:
        duplicate_stmt = duplicate_stmt.where(DailyLog.department == department)
    if session.exec(duplicate_stmt).first():
        raise ValueError("该日志已提交，请在日志库中编辑")

    log = DailyLog(
        log_type=log_type,
        department=department,
        project_id=project_id,
        project_name=project_name,
        user_id=current_user.id,
        user_name=current_user.full_name or current_user.username,
        log_date=target_date,
        content=content,
        source=source,
    )
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


def update_daily_log(session: Session, log: DailyLog, current_user: User, content: str) -> DailyLog:
    if not can_edit_log(log, current_user):
        raise PermissionError("日志仅可由本人在填写当天或次日编辑")
    text = (content or "").strip()
    if not text:
        raise ValueError("请填写工作内容")
    log.content = text
    log.updated_at = datetime.now()
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


def has_submitted_today(session: Session, user_id: int, target_date: Optional[date] = None) -> bool:
    return session.exec(
        select(DailyLog.id).where(
            DailyLog.user_id == user_id,
            DailyLog.log_date == (target_date or date.today()),
        )
    ).first() is not None


def today_schedule_items(
    session: Session,
    user_id: int,
    target_date: Optional[date] = None,
) -> list[AgendaItem]:
    """Build the user's real daily agenda from schedules and applicable WBS.

    A project manager sees dated WBS tasks for projects they manage.  A staffed
    task owner sees their own task, and an unassigned task is shown to the
    appointed manager through ``reminder_user_id``.  This is intentionally the
    shared source for the workbench, daily-log prompt, Feishu reminders, and
    the executive secretary's schedule query.
    """
    day = target_date or date.today()
    day_start = datetime.combine(day, datetime.min.time())
    day_end = day_start + timedelta(days=1)

    personal_schedules = session.exec(
        select(Schedule).where(
            Schedule.creator_id == user_id,
            Schedule.schedule_date == day,
        ).order_by(Schedule.scheduled_at.asc(), Schedule.created_at.asc())
    ).all()
    items = [
        AgendaItem(
            id=schedule.id,
            name=schedule.name,
            scheduled_at=schedule.scheduled_at,
            source="schedule",
            project_id=schedule.project_id,
            project_name=schedule.project_name,
            description=schedule.description,
            schedule_type=schedule.type,
        )
        for schedule in personal_schedules
        if schedule.id is not None
    ]

    wbs_rows = session.exec(
        select(Task, Project)
        .join(Project, Task.project_id == Project.id)
        .where(
            Task.start_time.is_not(None),
            Task.start_time < day_end,
            or_(Task.end_time.is_(None), Task.end_time >= day_start),
            Task.is_completed == False,
            Task.status != "Completed",
            or_(
                Task.assignee_id == user_id,
                Task.reminder_user_id == user_id,
                Project.manager_id == user_id,
            ),
        )
        .order_by(Task.start_time.asc(), Task.id.asc())
    ).all()
    for task, project in wbs_rows:
        if task.id is None:
            continue
        reminder_name = task.reminder_user_name or project.manager_name
        items.append(
            AgendaItem(
                id=task.id,
                name=task.name,
                scheduled_at=task.start_time,
                source="wbs",
                project_id=project.id,
                project_name=project.name,
                description=(
                    f"WBS任务；提醒对象：{reminder_name or '未设置'}"
                ),
                schedule_type="project",
                reminder_user_name=reminder_name,
            )
        )

    return sorted(
        items,
        key=lambda item: (item.scheduled_at or day_start, item.source, item.id),
    )


def eligible_reminder_users(session: Session) -> list[User]:
    return session.exec(
        select(User).where(
            User.is_active == True,
            User.role.in_([UserRole.PROJECT_MANAGER, UserRole.ENGINEER]),
        )
    ).all()


def _summary_user_scope(session: Session, current_user: User) -> list[User]:
    eligible = eligible_reminder_users(session)
    if current_user.role in (UserRole.ADMIN, UserRole.COMPANY_LEADER):
        return eligible
    if current_user.role == UserRole.PROJECT_MANAGER:
        team_ids = _managed_project_member_ids(session, current_user)
        team_ids.add(current_user.id)
        return [user for user in eligible if user.id in team_ids]
    if is_department_manager(current_user):
        return [user for user in eligible if user.department == current_user.department]
    return [user for user in eligible if user.id == current_user.id]


def completion_summary(session: Session, current_user: User, target_date: Optional[date] = None) -> dict:
    day = target_date or date.today()
    scoped_users = _summary_user_scope(session, current_user)
    ids = [user.id for user in scoped_users if user.id is not None]
    submitted_ids: set[int] = set()
    if ids:
        submitted_ids = set(session.exec(
            select(DailyLog.user_id).where(
                DailyLog.user_id.in_(ids), DailyLog.log_date == day,
            )
        ).all())
    missing = [user for user in scoped_users if user.id not in submitted_ids]
    return {
        "date": day,
        "total": len(scoped_users),
        "submitted": len(submitted_ids),
        "missing": missing,
    }


def format_schedules_for_reminder(schedules: Iterable[AgendaItem]) -> str:
    rows = []
    for schedule in schedules:
        occurrence = schedule.scheduled_at
        time_label = occurrence.strftime("%H:%M") if occurrence else "全天"
        source_prefix = "[WBS] " if schedule.source == "wbs" else ""
        project_label = f"（{schedule.project_name}）" if schedule.project_name else ""
        rows.append(f"- {time_label} {source_prefix}{schedule.name}{project_label}")
    return "\n".join(rows) if rows else "- 今日暂无已登记日程"


def format_log_list(logs: Iterable[DailyLog], heading: str) -> str:
    rows = []
    for log in logs:
        scope = log.project_name if log.log_type == "project" else (log.department or "部门")
        rows.append(f"- [{log.log_date}] {log.user_name}｜{scope}\n{log.content}")
    return heading + ("\n" + "\n".join(rows) if rows else "\n暂无可查看的日志。")
