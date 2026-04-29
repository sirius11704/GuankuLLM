from typing import Optional, List, Dict, Any
from sqlmodel import Field, SQLModel, Relationship
from datetime import datetime

class EditorDocumentBase(SQLModel):
    project_id: int = Field(foreign_key="project.id")
    module_type: str = Field(index=True) # Letter, Minutes, Feasibility, Plan, Monthly, Summary
    sub_type: Optional[str] = None # For Letter: Draft, Opinion; For Feasibility: Simple, Standard
    target_audience: Optional[str] = None # For Letter Draft: Superior, Rating, Subordinate
    title: str
    content: str # Can be JSON string for complex modules
    status: str = "Draft" # Draft, Final
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    sender: Optional[str] = None
    receiver: Optional[str] = None
    doc_date: Optional[datetime] = None

class EditorDocument(EditorDocumentBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

class EditorDocumentCreate(EditorDocumentBase):
    pass

class EditorDocumentRead(EditorDocumentBase):
    id: int

class EditorDocumentUpdate(SQLModel):
    title: Optional[str] = None
    content: Optional[str] = None
    status: Optional[str] = None
    updated_at: datetime = Field(default_factory=datetime.now)
    sender: Optional[str] = None
    receiver: Optional[str] = None
    doc_date: Optional[datetime] = None

class SuggestionRequest(SQLModel):
    project_id: int
    sub_type: str # Draft, Opinion
    target_audience: Optional[str] = None
    description: str

class PolishRequest(SQLModel):
    content: str
    sub_type: str # Draft, Opinion
    target_audience: Optional[str] = None

class MeetingMinutesRequest(SQLModel):
    project_id: int
    meeting_time: str
    meeting_topic: str
    attendees: str
    content: str

# --- Feasibility Report Models ---

class FeasibilityGenerateRequest(SQLModel):
    project_id: int
    report_type: str # Simple, Standard
    section_title: str
    user_input: Optional[str] = None

class FeasibilityStructureRequest(SQLModel):
    project_id: int
    report_type: str # Simple, Standard
    link_project: bool = False

class ReportSection(SQLModel):
    id: str
    title: str
    type: str # 'form', 'rich_text', 'table'
    content: Optional[str] = None
    data: Optional[List[Dict[str, Any]]] = None
    fields: Optional[List[Dict[str, Any]]] = None

class ReportExportRequest(SQLModel):
    project_id: Optional[int] = None
    report_title: str
    sections: List[ReportSection]

class PlanStructureRequest(SQLModel):
    project_id: int

class PlanGenerateRequest(SQLModel):
    project_id: int
    section_title: str
    user_input: Optional[str] = None

class MonthlyStructureRequest(SQLModel):
    project_id: int
    month: str # YYYY-MM

class MonthlyGenerateRequest(SQLModel):
    project_id: int
    month: str
    section_title: str
    user_input: Optional[str] = None

class MonthlyFullGenerateRequest(SQLModel):
    project_id: int
    month: str

class SummaryStructureRequest(SQLModel):
    project_id: int

class SummaryGenerateRequest(SQLModel):
    project_id: int
    section_title: str
    user_input: Optional[str] = None

# --- File Check Module ---
class FileCheckIssue(SQLModel):
    id: int
    original_text: str
    issue_type: str # Consistency, Policy, Format
    description: str
    suggestion: str
    severity: str # High, Medium, Low

class FileCheckResult(SQLModel):
    overall_score: int
    summary: str
    issues: List[FileCheckIssue]
    parsed_content: Optional[str] = None
    
class FileRewriteRequest(SQLModel):
    project_id: int
    source_content: str
    target_content: str

