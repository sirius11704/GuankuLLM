from typing import Optional
from datetime import datetime
from sqlmodel import Field, Relationship, SQLModel


class RiskRecordBase(SQLModel):
    project_id: int = Field(foreign_key="project.id")
    risk_type: str
    category: str = "Warning"
    level: str
    description: str
    trigger_count: int = 0
    status: str = "Pending"
    analysis_content: Optional[str] = None
    suggestion: Optional[str] = None
    engineer_response: Optional[str] = None
    responder_id: Optional[int] = None
    response_date: Optional[datetime] = None

    # Assignment and approval
    assignee_id: Optional[int] = Field(default=None, foreign_key="user.id")


class RiskRecord(RiskRecordBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.now)
    project: Optional["Project"] = Relationship(back_populates="risks")


class RiskLibraryItemBase(SQLModel):
    risk_type: str
    level: str
    description: str
    source: str = "System"
    project_id: Optional[int] = Field(default=None, foreign_key="project.id", nullable=True)


class RiskLibraryItem(RiskLibraryItemBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=datetime.now)


class RiskRecordCreate(RiskRecordBase):
    pass


class RiskRecordUpdate(SQLModel):
    status: Optional[str] = None
    engineer_response: Optional[str] = None
    responder_id: Optional[int] = None
    response_date: Optional[datetime] = None
    assignee_id: Optional[int] = None
    approver_id: Optional[int] = None
    is_urged: Optional[bool] = None
    approval_status: Optional[str] = None
    approval_comment: Optional[str] = None
    approval_date: Optional[datetime] = None
    initial_reported_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None


class RiskRecordRead(RiskRecordBase):
    id: int
    created_at: datetime

    assignee_name: Optional[str] = None
    reporter_name: Optional[str] = None
    approver_name: Optional[str] = None
    project_name: Optional[str] = None
    manager_id: Optional[int] = None
    manager_name: Optional[str] = None
    current_progress: Optional[str] = None
    can_response: bool = False
    can_approve: bool = False
    can_assign: bool = False
    can_urge: bool = False


class RiskLibraryItemCreate(RiskLibraryItemBase):
    pass


class RiskLibraryItemRead(RiskLibraryItemBase):
    id: int
    created_at: datetime
