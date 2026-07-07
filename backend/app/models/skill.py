"""蒸馏后的 Skill 模型"""
from typing import Optional
from datetime import datetime
from sqlmodel import SQLModel, Field
from sqlalchemy import Column, Text


class DistilledSkill(SQLModel, table=True):
    __tablename__ = "distilled_skill"
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    description: Optional[str] = None
    tag: Optional[str] = None
    content: Optional[str] = Field(default=None, sa_column=Column(Text))
    status: str = Field(default="draft")
    suggested_agent: Optional[str] = None
    create_new_agent: bool = Field(default=False)
    admin_notes: Optional[str] = None
    hermes_recommendation: Optional[str] = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class SkillCreate(SQLModel):
    name: str; description: Optional[str] = None
    tag: Optional[str] = None; content: Optional[str] = None


class SkillRead(SQLModel):
    id: int; name: str; description: Optional[str] = None
    tag: Optional[str] = None; content: Optional[str] = None
    status: str; suggested_agent: Optional[str] = None
    create_new_agent: bool; admin_notes: Optional[str] = None
    hermes_recommendation: Optional[str] = None
    created_at: datetime; updated_at: datetime


class SkillUpdate(SQLModel):
    name: Optional[str] = None; description: Optional[str] = None
    status: Optional[str] = None; suggested_agent: Optional[str] = None
    admin_notes: Optional[str] = None
