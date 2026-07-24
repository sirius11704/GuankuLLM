from typing import List, Optional, TYPE_CHECKING
from datetime import datetime, date
from sqlmodel import Field, Relationship, SQLModel

# Forward references
if TYPE_CHECKING:
    from app.models.user import User
    from app.models.risk import RiskRecord
    from app.models.evaluation import PostEvaluation

# We need UserRead for the Read model, and it's safe to import if UserRead doesn't import Project
# But app.models.user might import Project.
# Let's try to import it inside the file but after imports.
# Or just use forward ref in Read model? Pydantic requires actual class for schema.
# Let's import it.
try:
    from app.models.user import UserRead
except ImportError:
    # Handle circular import if necessary, but usually models are in one package
    pass

# Participating Unit
class ParticipatingUnitBase(SQLModel):
    project_id: int = Field(foreign_key="project.id")
    name: str
    service_content: Optional[str] = None
    contact_person: Optional[str] = None
    contact_info: Optional[str] = None
    contract_file_path: Optional[str] = None

class ParticipatingUnit(ParticipatingUnitBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project: Optional["Project"] = Relationship(back_populates="participating_units")

class ParticipatingUnitCreate(SQLModel):
    name: str
    service_content: Optional[str] = None
    contact_person: Optional[str] = None
    contact_info: Optional[str] = None
    contract_file_path: Optional[str] = None
    project_id: Optional[int] = None

class ParticipatingUnitRead(ParticipatingUnitBase):
    id: int

class ProjectBase(SQLModel):
    name: str = Field(index=True)
    location: str
    industry_type: str
    status: str = "Planning"
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    manager_id: Optional[int] = Field(default=None, foreign_key="user.id")
    manager_name: Optional[str] = None

    # Extended Fields for Registration
    project_type: Optional[str] = None # 建筑、土木、机电、IT
    overview: Optional[str] = None # 项目概况
    country_code: Optional[str] = None
    construction_unit_name: Optional[str] = None
    construction_unit_credit_code: Optional[str] = None
    construction_unit_type: Optional[str] = None # 机关、事业单位、国企、私企
    construction_unit_address: Optional[str] = None
    construction_unit_manager: Optional[str] = None
    construction_unit_manager_contact: Optional[str] = None
    approval_department: Optional[str] = None # 发改委、财政、上级主管部门、企业内部立项
    approval_file_path: Optional[str] = None
    investment_scale: Optional[float] = None
    investment_source: Optional[str] = None # 财政资金、自有资金、银行贷款、REITs、PPP
    contract_amount: Optional[float] = None # 合同金额（万元）
    contract_field: Optional[str] = None # 合同领域：全过程咨询、项目可行性研究、专项研究报告编制、项目管理咨询、项目专项咨询
    
    # Specific files
    fund_approval_file_path: Optional[str] = None
    planning_permit_file_path: Optional[str] = None
    construction_permit_file_path: Optional[str] = None
    

class Project(ProjectBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    
    # Relationships
    manager: Optional["User"] = Relationship(back_populates="managed_projects")
    tasks: List["Task"] = Relationship(back_populates="project", sa_relationship_kwargs={"cascade": "all, delete-orphan"})
    work_logs: List["WorkLog"] = Relationship(back_populates="project", sa_relationship_kwargs={"cascade": "all, delete-orphan"})
    risks: List["RiskRecord"] = Relationship(back_populates="project", sa_relationship_kwargs={"cascade": "all, delete-orphan"})
    personnel_plan: List["PersonnelPlanItem"] = Relationship(back_populates="project", sa_relationship_kwargs={"cascade": "all, delete-orphan"})
    workflow: Optional["ProjectWorkflow"] = Relationship(back_populates="project", sa_relationship_kwargs={"cascade": "all, delete-orphan"})
    participating_units: List["ParticipatingUnit"] = Relationship(back_populates="project", sa_relationship_kwargs={"cascade": "all, delete-orphan"})
    post_evaluation: Optional["PostEvaluation"] = Relationship(sa_relationship_kwargs={"uselist": False})
    contracts: List["Contract"] = Relationship(back_populates="project", sa_relationship_kwargs={"cascade": "all, delete-orphan"})

class ProjectCreate(ProjectBase):
    pass

class ProjectUpdate(SQLModel):
    name: Optional[str] = None
    location: Optional[str] = None
    industry_type: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    manager_id: Optional[int] = None
    manager_name: Optional[str] = None
    project_type: Optional[str] = None
    overview: Optional[str] = None
    contract_amount: Optional[float] = None
    country_code: Optional[str] = None
    construction_unit_name: Optional[str] = None
    construction_unit_credit_code: Optional[str] = None
    construction_unit_type: Optional[str] = None
    construction_unit_address: Optional[str] = None
    construction_unit_manager: Optional[str] = None
    construction_unit_manager_contact: Optional[str] = None
    approval_department: Optional[str] = None
    approval_file_path: Optional[str] = None
    investment_scale: Optional[float] = None
    investment_source: Optional[str] = None
    fund_approval_file_path: Optional[str] = None
    planning_permit_file_path: Optional[str] = None
    construction_permit_file_path: Optional[str] = None

class ProjectRead(ProjectBase):
    id: int
    all_tasks_completed: bool = False

# WBS / Task
class TaskBase(SQLModel):
    name: str
    parent_id: Optional[int] = Field(default=None, foreign_key="task.id")
    assignee_id: Optional[int] = Field(default=None, foreign_key="user.id")
    assignee_name: Optional[str] = None
    # The person who receives this WBS task in the daily agenda.  It is the
    # assignee when one exists; otherwise it falls back to the project manager.
    # Keep this as a scalar rather than a second ORM relationship to User;
    # Task.assignee remains the only ownership relationship.
    reminder_user_id: Optional[int] = Field(default=None)
    reminder_user_name: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    actual_start_time: Optional[datetime] = None
    actual_end_time: Optional[datetime] = None
    status: str = "Pending"
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    
    # New Fields
    is_completed: bool = False
    predecessor_ids: Optional[str] = None # Comma separated IDs

class Task(TaskBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project: Optional[Project] = Relationship(back_populates="tasks")
    assignee: Optional["User"] = Relationship(back_populates="assigned_tasks")

class TaskCreate(TaskBase):
    pass

class TaskRead(TaskBase):
    id: int

class TaskUpdate(SQLModel):
    name: Optional[str] = None
    assignee_id: Optional[int] = None
    assignee_name: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    status: Optional[str] = None
    is_completed: Optional[bool] = None
    predecessor_ids: Optional[str] = None
    actual_start_time: Optional[datetime] = None
    actual_end_time: Optional[datetime] = None

# Work Log
class WorkLogBase(SQLModel):
    project_id: int = Field(foreign_key="project.id")
    user_id: Optional[int] = Field(default=None, foreign_key="user.id")
    user_name: str # Keep for display or fallback
    log_date: date
    hours: float = Field(default=8.0) # Final approved hours for cost analysis
    content: str
    attachment_path: Optional[str] = None
    
    # Status Fields
    status: str = Field(default="Submitted") # Submitted, Returned, Saved

class WorkLog(WorkLogBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project: Optional[Project] = Relationship(back_populates="work_logs")
    
class WorkLogCreate(WorkLogBase):
    pass

class WorkLogRead(WorkLogBase):
    id: int

# Personnel Plan
class PersonnelPlanItemBase(SQLModel):
    project_id: int = Field(foreign_key="project.id")
    role: str
    responsibilities: str
    count: int = 1
    
    # Assignment (Legacy single user fields kept for compatibility if needed, or ignored)
    actual_user_id: Optional[int] = Field(default=None, foreign_key="user.id")
    actual_user_name: Optional[str] = None

class PersonnelAssignment(SQLModel, table=True):
    personnel_plan_item_id: int = Field(foreign_key="personnelplanitem.id", primary_key=True)
    user_id: int = Field(foreign_key="user.id", primary_key=True)

class PersonnelPlanItem(PersonnelPlanItemBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project: Optional[Project] = Relationship(back_populates="personnel_plan")
    assigned_users: List["User"] = Relationship(link_model=PersonnelAssignment)

class PersonnelPlanItemCreate(PersonnelPlanItemBase):
    pass

class PersonnelPlanItemUpdate(SQLModel):
    actual_user_id: Optional[int] = None
    actual_user_name: Optional[str] = None
    assigned_user_ids: Optional[List[int]] = None

class PersonnelPlanItemRead(PersonnelPlanItemBase):
    id: int
    assigned_users: List["UserRead"] = []

# Project Workflow
class ProjectWorkflowBase(SQLModel):
    project_id: int = Field(foreign_key="project.id", unique=True) # One workflow per project
    mermaid_code: str
    description: str

class ProjectWorkflow(ProjectWorkflowBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project: Optional[Project] = Relationship(back_populates="workflow")

class ProjectWorkflowRead(ProjectWorkflowBase):
    id: int
