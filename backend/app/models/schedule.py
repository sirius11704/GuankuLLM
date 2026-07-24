"""
日程模型 - 独立于 WBS Task，属于后评价纠错补充
不录入项目进度计划，用于记录项目实施过程中的纠错行为
"""
from datetime import date, datetime
from typing import Optional
from sqlmodel import SQLModel, Field


class Schedule(SQLModel, table=True):
    """日程"""
    __tablename__ = "schedule"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    description: Optional[str] = Field(default=None)

    # 关联项目 (nullable: 普通日程无关联)
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    project_name: Optional[str] = Field(default=None)

    # 日程日期
    schedule_date: date = Field(index=True)
    # Precise occurrence time. schedule_date is retained for calendar and
    # backward compatibility with existing date-only records.
    scheduled_at: Optional[datetime] = Field(default=None, index=True)

    # 类型: normal = 普通日程, project = 项目日程
    type: str = Field(default="normal", index=True)

    # 创建者
    creator_id: Optional[int] = Field(default=None, foreign_key="user.id")
    creator_name: Optional[str] = Field(default=None)

    # 来源: web | wecom | hermes
    source: str = Field(default="web")

    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class ScheduleCreate(SQLModel):
    name: str
    description: Optional[str] = None
    project_id: Optional[int] = None
    schedule_date: Optional[date] = None
    scheduled_at: Optional[datetime] = None
    type: str = "normal"
    source: str = "web"


class ScheduleRead(SQLModel):
    id: int
    name: str
    description: Optional[str] = None
    project_id: Optional[int] = None
    project_name: Optional[str] = None
    schedule_date: date
    scheduled_at: Optional[datetime] = None
    type: str
    creator_id: Optional[int] = None
    creator_name: Optional[str] = None
    source: str
    created_at: datetime
    updated_at: datetime


class ScheduleUpdate(SQLModel):
    name: Optional[str] = None
    description: Optional[str] = None
    project_id: Optional[int] = None
    schedule_date: Optional[date] = None
    scheduled_at: Optional[datetime] = None
    type: Optional[str] = None
