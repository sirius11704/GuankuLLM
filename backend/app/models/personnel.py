"""人员管理模型"""
from datetime import datetime
from typing import Optional
from sqlmodel import SQLModel, Field


class Personnel(SQLModel, table=True):
    """系统人员"""
    __tablename__ = "personnel"

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    age: Optional[int] = Field(default=None)
    gender: Optional[str] = Field(default=None)
    titles: Optional[str] = Field(default="[]")       # JSON array of strings
    qualifications: Optional[str] = Field(default="[]") # JSON array of strings
    department: Optional[str] = Field(default=None)
    system_user_id: Optional[int] = Field(default=None, foreign_key="user.id")
    agent_key: Optional[str] = Field(default=None)
    feishu_union_id: Optional[str] = Field(default=None, index=True)
    status: Optional[str] = Field(default="空闲")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class PersonnelAchievement(SQLModel, table=True):
    """人员业绩"""
    __tablename__ = "personnel_achievement"
    id: Optional[int] = Field(default=None, primary_key=True)
    personnel_id: int = Field(foreign_key="personnel.id", index=True)
    project_name: str
    industry: Optional[str] = Field(default=None)
    overview: Optional[str] = Field(default=None)
    responsibility: Optional[str] = Field(default=None)
    system_project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    created_at: datetime = Field(default_factory=datetime.now)


class PersonnelCreate(SQLModel):
    name: str
    age: Optional[int] = None
    gender: Optional[str] = None
    titles: Optional[str] = "[]"
    qualifications: Optional[str] = "[]"
    department: Optional[str] = None
    system_user_id: Optional[int] = None
    agent_key: Optional[str] = None
    feishu_union_id: Optional[str] = None
    status: Optional[str] = "空闲"


class PersonnelUpdate(SQLModel):
    name: Optional[str] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    titles: Optional[str] = None
    qualifications: Optional[str] = None
    department: Optional[str] = None
    system_user_id: Optional[int] = None
    agent_key: Optional[str] = None
    feishu_union_id: Optional[str] = None
    status: Optional[str] = None


class PersonnelRead(SQLModel):
    id: int
    name: str
    age: Optional[int] = None
    gender: Optional[str] = None
    titles: Optional[str] = None
    qualifications: Optional[str] = None
    department: Optional[str] = None
    system_user_id: Optional[int] = None
    agent_key: Optional[str] = None
    feishu_union_id: Optional[str] = None
    status: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class AchievementCreate(SQLModel):
    project_name: str
    industry: Optional[str] = None
    overview: Optional[str] = None
    responsibility: Optional[str] = None
    system_project_id: Optional[int] = None


class AchievementRead(SQLModel):
    id: int
    personnel_id: int
    project_name: str
    industry: Optional[str] = None
    overview: Optional[str] = None
    responsibility: Optional[str] = None
    system_project_id: Optional[int] = None
    created_at: datetime
