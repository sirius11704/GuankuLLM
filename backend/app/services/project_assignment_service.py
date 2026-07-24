"""Authoritative WBS assignment rules.

The personnel plan is the only source of truth for who can be assigned a
project task.  A project manager is deliberately not silently added to that
list: when a task is unassigned, the manager is used as its reminder owner
instead.
"""
from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from app.models.project import PersonnelAssignment, PersonnelPlanItem, Project, Task
from app.models.user import User


def project_staff_user_ids(session: Session, project_id: int) -> set[int]:
    """Return the users explicitly placed in this project's personnel plan."""
    rows = session.exec(
        select(PersonnelAssignment.user_id)
        .join(
            PersonnelPlanItem,
            PersonnelPlanItem.id == PersonnelAssignment.personnel_plan_item_id,
        )
        .where(PersonnelPlanItem.project_id == project_id)
    ).all()
    return {user_id for user_id in rows if user_id is not None}


def assign_task_or_default_reminder(
    session: Session,
    task: Task,
    project: Project,
    assignee_id: Optional[int],
) -> None:
    """Assign a staffed member, or leave the task unassigned and notify the PM.

    This function is used by every write path (web, AI, and WBS generation),
    rather than trusting a front-end drop-down to enforce the rule.
    """
    if assignee_id is not None:
        if assignee_id not in project_staff_user_ids(session, project.id):
            raise ValueError("WBS任务负责人必须先在该项目的人员分工中完成分配")
        assignee = session.get(User, assignee_id)
        if not assignee or not assignee.is_active:
            raise ValueError("任务负责人不存在或已停用")
        task.assignee_id = assignee.id
        task.assignee_name = assignee.full_name or assignee.username
        task.reminder_user_id = assignee.id
        task.reminder_user_name = task.assignee_name
        return

    # There is no task owner.  The appointed project manager remains the
    # accountable reminder recipient until a staffed member is assigned.
    task.assignee_id = None
    task.assignee_name = None
    manager = session.get(User, project.manager_id) if project.manager_id else None
    task.reminder_user_id = manager.id if manager else None
    task.reminder_user_name = (
        (manager.full_name or manager.username) if manager else project.manager_name
    )


def apply_default_reminder(session: Session, task: Task, project: Project) -> None:
    """Normalise imported/generated tasks that do not specify an owner."""
    if task.assignee_id is None:
        assign_task_or_default_reminder(session, task, project, None)
        return
    assign_task_or_default_reminder(session, task, project, task.assignee_id)


def reconcile_project_task_assignments(session: Session, project: Project) -> int:
    """Remove stale WBS owners after the project's personnel plan changes."""
    staffed_ids = project_staff_user_ids(session, project.id)
    changed = 0
    for task in session.exec(select(Task).where(Task.project_id == project.id)).all():
        if task.assignee_id is None:
            if task.reminder_user_id != project.manager_id:
                assign_task_or_default_reminder(session, task, project, None)
                session.add(task)
                changed += 1
            continue
        if task.assignee_id not in staffed_ids:
            assign_task_or_default_reminder(session, task, project, None)
            session.add(task)
            changed += 1
        elif task.reminder_user_id != task.assignee_id:
            apply_default_reminder(session, task, project)
            session.add(task)
            changed += 1
    return changed
