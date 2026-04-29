from typing import Optional
from datetime import datetime
from sqlmodel import Field, SQLModel
from sqlalchemy import Text, Column

class KnowledgeItemBase(SQLModel):
    title: str
    category: str # Policy, Experience, Industry Report, Deliverable, Management File
    content_summary: Optional[str] = None
    file_path: str
    tags: Optional[str] = None
    upload_date: datetime = Field(default_factory=datetime.now)
    
    # Enhanced Fields for AI Analysis
    # Compatibility fix: Use sa_column=Column(Text) for older sqlmodel versions
    # parsed_content: Optional[str] = Field(default=None, sa_type=Text) 
    parsed_content: Optional[str] = Field(default=None, sa_column=Column(Text)) # Full parsed text
    project_id: Optional[int] = Field(default=None, foreign_key="project.id") # Associated project if any
    
    # Structured Metadata (JSON string)
    # e.g., {"meeting_date": "2024-01-01", "attendees": ["Alice", "Bob"], "key_decisions": "..."}
    meta_info: Optional[str] = None 

    # New fields for Manual Entry
    task_node: Optional[str] = None # e.g. "Land Leveling", "Preliminary Planning"
    is_manual: bool = False
    source: str = "File" # "File" or "Manual"

class KnowledgeItem(KnowledgeItemBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)

class KnowledgeItemCreate(KnowledgeItemBase):
    pass

class KnowledgeItemRead(KnowledgeItemBase):
    id: int

class KnowledgeItemReadSummary(SQLModel):
    id: int
    title: str
    category: str
    content_summary: Optional[str] = None
    file_path: str
    tags: Optional[str] = None
    upload_date: datetime
    project_id: Optional[int] = None
    meta_info: Optional[str] = None
    task_node: Optional[str] = None
    is_manual: bool = False
    source: str = "File"

