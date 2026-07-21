"""Central authorization rules for Web, Feishu and agent-facing project access."""
from __future__ import annotations

from sqlmodel import Session, select

from app.models.project import PersonnelPlanItem, Project
from app.models.user import User, UserRole


def is_project_member(project_id: int, user_id: int, session: Session) -> bool:
    """The project-personnel assignment is the only engineer project scope."""
    items = session.exec(
        select(PersonnelPlanItem).where(PersonnelPlanItem.project_id == project_id)
    ).all()
    return any(any(member.id == user_id for member in item.assigned_users) for item in items)


def can_read_project(project: Project, user: User, session: Session) -> bool:
    if user.role in (UserRole.ADMIN, UserRole.COMPANY_LEADER):
        return True
    if project.manager_id == user.id:
        return True
    return bool(project.id) and is_project_member(project.id, user.id, session)


def can_write_project(project: Project, user: User) -> bool:
    return user.role == UserRole.ADMIN or project.manager_id == user.id


def can_manage_project_members(project: Project, user: User) -> bool:
    return can_write_project(project, user)


def can_access_hermes(user: User) -> bool:
    return user.role == UserRole.ADMIN

