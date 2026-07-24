from datetime import datetime
from typing import Optional
from sqlmodel import Field, SQLModel


class FeishuOnboardingConfig(SQLModel, table=True):
    __tablename__ = "feishu_onboarding_config"
    id: Optional[int] = Field(default=None, primary_key=True)
    app_id: str = Field(default="")
    app_secret: str = Field(default="")
    enabled: bool = Field(default=False)
    reviewer_user_id: Optional[int] = Field(default=1, foreign_key="user.id")
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)


class OnboardingRequest(SQLModel, table=True):
    __tablename__ = "onboarding_request"
    id: Optional[int] = Field(default=None, primary_key=True)
    feishu_union_id: str = Field(index=True, unique=True)
    feishu_open_id: str = Field(default="")
    feishu_name: str = Field(default="")
    token: str = Field(index=True, unique=True)
    status: str = Field(default="pending_profile", index=True)
    full_name: str = Field(default="")
    department: str = Field(default="")
    password_hash: str = Field(default="")
    initial_password_encrypted: str = Field(default="")
    requested_project_name: str = Field(default="")
    requested_position: str = Field(default="")
    matched_project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    approved_role: str = Field(default="Professional Engineer")
    system_user_id: Optional[int] = Field(default=None, foreign_key="user.id")
    expires_at: datetime
    submitted_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
