"""Unified department and project daily-log records."""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class DailyLog(SQLModel, table=True):
    """A daily log authored by one system user.

    ``log_type`` is either ``department`` or ``project``.  Department logs
    deliberately do not carry a project reference, while project logs retain a
    stable project id and the project name as a display snapshot.
    """

    __tablename__ = "daily_log"

    id: Optional[int] = Field(default=None, primary_key=True)
    log_type: str = Field(default="department", index=True, max_length=20)
    department: Optional[str] = Field(default=None, index=True, max_length=100)
    project_id: Optional[int] = Field(default=None, foreign_key="project.id", index=True)
    project_name: Optional[str] = Field(default=None, max_length=255)
    user_id: int = Field(foreign_key="user.id", index=True)
    user_name: str = Field(max_length=100)
    log_date: date = Field(index=True)
    content: str
    source: str = Field(default="web", max_length=30)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class DailyLogCreate(SQLModel):
    log_type: str
    project_id: Optional[int] = None
    content: str


class DailyLogUpdate(SQLModel):
    content: str


class DailyLogRead(SQLModel):
    id: int
    log_type: str
    department: Optional[str] = None
    project_id: Optional[int] = None
    project_name: Optional[str] = None
    user_id: int
    user_name: str
    log_date: date
    content: str
    source: str
    created_at: datetime
    updated_at: datetime
    can_edit: bool = False
    can_delete: bool = False
    can_edit: bool = False
    can_delete: bool = False


class DailyLogDraft(SQLModel, table=True):
    """A short-lived Feishu executive-secretary log drafting session.

    The draft deliberately holds the proposed content and scope outside the
    formal daily-log table.  A Feishu reply must explicitly confirm the draft
    before it can become a submitted log.
    """

    __tablename__ = "daily_log_draft"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True, unique=True)
    draft_date: date = Field(index=True)
    content: str = Field(default="")
    log_type: str = Field(default="department", max_length=20)
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    project_name: Optional[str] = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
