from typing import Optional, List
from sqlmodel import Field, SQLModel, Relationship
from enum import Enum
import json
from datetime import datetime

class UserRole(str, Enum):
    ADMIN = "Administrator"
    COMPANY_LEADER = "Company Leader"
    PROJECT_MANAGER = "Project Manager"
    ENGINEER = "Professional Engineer"
    GUEST = "Guest"

ROLE_LABELS = {UserRole.ADMIN: "管理员", UserRole.PROJECT_MANAGER: "高级权限", UserRole.ENGINEER: "普通权限", UserRole.GUEST: "游客"}

class UserBase(SQLModel):
    username: str = Field(index=True, unique=True)
    full_name: str
    role: UserRole = Field(default=UserRole.ENGINEER)
    email: Optional[str] = None
    phone: Optional[str] = None
    department: Optional[str] = None
    gender: Optional[str] = None
    age: Optional[int] = None
    age: Optional[int] = None
    personnel_status: Optional[str] = Field(default="在岗")
    must_change_password: bool = Field(default=False)
    agent_access_json: str = Field(default="[]")
    agent_access_configured: bool = Field(default=False)
    profile_json: str = Field(default="{}")
    profile_editors_json: str = Field(default="[]")
    departed_at: Optional[datetime] = None
    last_login_at: Optional[datetime] = None
    agent_access_json: str = Field(default="[]")
    agent_access_configured: bool = Field(default=False)
    must_change_password: bool = Field(default=False)
    department: Optional[str] = None
    gender: Optional[str] = None
    age: Optional[int] = None
    age: Optional[int] = None
    personnel_status: Optional[str] = Field(default="在岗")
    is_active: bool = True
    
    # Expert Profile Fields
    title: Optional[str] = Field(default=None, description="Job Title e.g. Senior Engineer")
    specialties: Optional[str] = Field(default=None, description="Comma separated specialties")
    certificates: Optional[str] = Field(default=None, description="Comma separated certificates")
    years_of_experience: int = Field(default=0)
    
    # Store permissions as a JSON string list of permission codes
    permissions_json: str = "[]" 
    
    # Auth
    notes: Optional[str] = Field(default=None, description="备注，如职位/部门等，显示在用户信息中")
    hashed_password: Optional[str] = None

    def get_permissions(self) -> List[str]:
        try:
            return json.loads(self.permissions_json)
        except:
            return []

    def set_permissions(self, perms: List[str]):
        self.permissions_json = json.dumps(perms)

class User(UserBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    
    # Relationships
    managed_projects: List["Project"] = Relationship(back_populates="manager")
    assigned_tasks: List["Task"] = Relationship(back_populates="assignee")

class UserCreate(UserBase):
    password: str

class UserRead(UserBase):
    id: int

class UserUpdate(SQLModel):
    full_name: Optional[str] = None
    role: Optional[UserRole] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    department: Optional[str] = None
    gender: Optional[str] = None
    personnel_status: Optional[str] = None
    department: Optional[str] = None
    gender: Optional[str] = None
    personnel_status: Optional[str] = None
    is_active: Optional[bool] = None
    permissions_json: Optional[str] = None
    title: Optional[str] = None
    specialties: Optional[str] = None
    certificates: Optional[str] = None
    years_of_experience: Optional[int] = None
    password: Optional[str] = None
