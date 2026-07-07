from typing import Optional
from datetime import datetime
from sqlmodel import Field, SQLModel
from sqlalchemy import Text, Column

class KnowledgeItemBase(SQLModel):
    title: str
    category: str
    content_summary: Optional[str] = None
    file_path: str
    tags: Optional[str] = None
    upload_date: datetime = Field(default_factory=datetime.now)
    parsed_content: Optional[str] = Field(default=None, sa_column=Column(Text))
    project_id: Optional[int] = Field(default=None, foreign_key="project.id")
    meta_info: Optional[str] = None
    task_node: Optional[str] = None
    is_manual: bool = False
    source: str = "File"
    call_count: int = Field(default=0)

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
    call_count: int = 0
